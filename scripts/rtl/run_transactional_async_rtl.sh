#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
mkdir -p build/transactional_async
iverilog -g2012 -s async_handshake_tb -o build/transactional_async/handshake.vvp \
  trama/rtl/async_fork2.sv trama/rtl/async_rendezvous.sv trama/rtl/async_merge2_transactional.sv \
  tests/rtl/async_handshake_tb.sv
vvp build/transactional_async/handshake.vvp | tee build/transactional_async/handshake.log
grep -q '^TRAMA_ASYNC_HANDSHAKE_PASS$' build/transactional_async/handshake.log

iverilog -g2012 -s async_elastic_buffer_tb -o build/transactional_async/elastic.vvp \
  trama/rtl/async_elastic_buffer.sv tests/rtl/async_elastic_buffer_tb.sv
vvp build/transactional_async/elastic.vvp | tee build/transactional_async/elastic.log
grep -q '^TRAMA_ELASTIC_BUFFER_PASS ' build/transactional_async/elastic.log
