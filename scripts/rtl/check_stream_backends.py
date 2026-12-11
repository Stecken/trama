"""Compare accepted words from the clocked RTL/netlist or ACT CHP with the same TNet fixture."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trama.cli import main as compile_trama


def sync_bench(words: list[int]) -> str:
    init = "\n".join(f"    words[{i}] = 8'd{word};" for i, word in enumerate(words))
    return f"""
module bench;
  reg clk=0, reset_n=0, in_valid=0, out_ready=0;
  reg [7:0] in_data=0, held;
  wire in_ready, out_valid;
  wire [7:0] out_data;
  integer cycles=0, sent=0, stalls=0;
  reg waiting=0;
  reg [7:0] words[0:{len(words)-1}];
  trama_sync_top dut(clk,reset_n,in_data,in_valid,in_ready,out_data,out_valid,out_ready);
  always #5 clk=~clk;
  always @(posedge clk) if (reset_n) begin
    if (waiting && (!out_valid || out_data !== held)) $fatal(1,"stalled offer changed");
    waiting = out_valid && !out_ready;
    if (waiting) begin held=out_data; stalls=stalls+1; end
    if (out_valid && out_ready) $display("TRAMA_WORD %0d", out_data);
    if (in_valid && in_ready) sent=sent+1;
    cycles=cycles+1;
  end
  initial begin
{init}
    repeat(2) @(negedge clk);
    reset_n=1;
    repeat(500) begin
      in_valid = sent < {len(words)};
      if (in_valid) in_data=words[sent];
      out_ready = cycles % 17 >= 10;
      @(negedge clk);
    end
    if (sent != {len(words)} || stalls == 0 || out_valid) $fatal(1,"fixture did not drain under stalls");
    $finish;
  end
endmodule
"""


def act_bench(words: list[int], circuit: bool = False) -> str:
    sends = "; ".join(f"X!{word}" for word in words)
    design = "bundled.act" if circuit else "stream.act"
    top = "ring_decomp_trama_stream" if circuit else "trama_stream"
    reset = "Initialize { actions { Reset+ }; actions { Reset- } }" if circuit else ""
    return f'''import "{design}";
defproc source(chan!(int<8>) X) {{ chp {{ {sends}; log("TRAMA_SENT") }} }}
defproc sink(chan?(int<8>) X) {{ int<8> x; chp {{ *[ X?x; log("TRAMA_WORD ", x) ] }} }}
defproc bench() {{ source a; {top} dut(a.X,); sink b(dut.R); }}
{reset}
'''


def run(command: list[str], directory: Path, stdin: str | None = None) -> str:
    result = subprocess.run(command, cwd=directory, input=stdin, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=90)
    if result.returncode:
        raise RuntimeError(result.stdout)
    return result.stdout


def capture_trace(log: str, channel: str, expected: list[int]) -> dict:
    """Check every digital transition at one watched eight-bit bundled-data channel."""
    pattern = rf"^\[\s*(\d+)\] <[^>]+>\s+dut\.{re.escape(channel)}\.(r|a|d\[\d+\]) := (\S+)"
    handshake = (("r", "1"), ("a", "1"), ("r", "0"), ("a", "0"))
    bits = [None] * 8
    phase = 0
    last_change = None
    observed, margins = [], []
    for stamp, pin, value in re.findall(pattern, log, re.M):
        tick = int(stamp)
        if pin.startswith("d["):
            if phase in (1, 2):
                raise ValueError(f"{channel} data changed with request high at {tick}")
            bits[int(pin[2:-1])] = value
            last_change = tick
            continue
        if (pin, value) != handshake[phase]:
            raise ValueError(f"{channel} unexpected {pin}={value} at {tick}")
        if phase == 0:
            if last_change is None or last_change >= tick or any(bit not in ("0", "1") for bit in bits):
                raise ValueError(f"{channel} lacks settled data before request at {tick}")
            observed.append(int("".join(reversed(bits)), 2))
            margins.append(tick - last_change)
        phase = (phase + 1) % 4
    if phase or observed != expected:
        raise ValueError(f"{channel} incomplete handshake or unexpected captures: {observed}")
    return {"observed": observed, "minimum_setup_ticks": min(margins), "stable_while_request_high": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("sync", "act"))
    args = parser.parse_args()
    name = "clocked_stream"
    source = ROOT / f"examples/{name}.trama"
    fixture = ROOT / f"examples/{name}.inputs.json"
    out = ROOT / "build/stream_backends" / args.target
    option = "--sync-rtl" if args.target == "sync" else "--act-chp"
    if compile_trama(["compile", str(source), option, "--simulate", str(fixture), "-o", str(out)]):
        return 1
    words = json.loads(fixture.read_text())["input"]
    reference = json.loads((out / "simulation.json").read_text())
    if not reference["quiesced"]:
        raise ValueError("TNet fixture did not drain")
    logs = {}
    if args.target == "act":
        (out / "bench.act").write_text(act_bench(words))
        logs["chp"] = run(["actsim", "bench.act", "bench"], out, "cycle\nquit\n")
        run(["synth2", "-F", "decomp", "-p", "trama_stream", "-o", "decomposed.act", "stream.act"], out)
        run(["synth2", "-F", "ring", "-ref=1", "-C", "bd", "-p", "decomp_trama_stream",
             "-o", "bundled.act", "decomposed.act"], out)
        (out / "circuit_bench.act").write_text(act_bench(words, circuit=True))
        mapped = [(word + 1) % 256 for word in words]
        output = reference["outputs"]["output"]
        channels = {"c1": mapped, "c2": mapped, "c7": output, "R": output}
        pins = ["r", "a", *(f"d[{i}]" for i in range(8))]
        watches = " ".join(f"dut.{channel}.{pin}" for channel in channels for pin in pins)
        logs["prs"] = run(["actsim", "-ref=2", "circuit_bench.act", "bench"], out,
                          f"watch {watches}\nadvance 500000\nquit\n")
        fallback = re.findall(r"WARNING: (\S+): substituting chp model", logs["prs"])
        if any(proc not in ("sink<>", "source<>") for proc in fallback):
            raise ValueError(f"unexpected behavioral fallback in circuit simulation: {fallback}")
    else:
        (out / "bench.sv").write_text(sync_bench(words))
        run(["yosys", "-qp", "read_verilog -sv sync_top.sv; synth -top trama_sync_top; write_verilog -noattr netlist.v"], out)
        for implementation in ("sync_top.sv", "netlist.v"):
            run(["iverilog", "-g2012", "-s", "bench", "-o", "bench.vvp", implementation, "bench.sv"], out)
            logs[implementation] = run(["vvp", "bench.vvp"], out)
    expected = reference["outputs"]["output"]
    results = {}
    for implementation, log in logs.items():
        (out / f"{implementation}.log").write_text(log)
        words_seen = re.findall(r"TRAMA_WORD\s+(\S+)", log)
        observed = [int(word) if word.isdecimal() else word for word in words_seen]
        passed = observed == expected and (args.target != "act" or "TRAMA_SENT" in log)
        results[implementation] = {"expected": expected, "observed": observed, "passed": passed}
        if implementation == "prs":
            diagnostics = re.findall(r"(?m)^\[\s*\d+\] <[^>]+>\s+WARNING: (.+?) on ", log)
            results[implementation]["circuit_warnings"] = dict(Counter(diagnostics))
            results[implementation]["captures"] = {channel: capture_trace(log, channel, values)
                                                   for channel, values in channels.items()}
    print(json.dumps(results))
    (out / "comparison.json").write_text(json.dumps(results, indent=2) + "\n")
    return 0 if all(result["passed"] for result in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
