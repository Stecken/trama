FROM python:3.12-slim-bookworm

ARG OSS_CAD_VERSION=2026-08-30
ARG OSS_CAD_URL=https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-08-30/oss-cad-suite-linux-x64-20260830.tgz

RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates curl git make \
    && rm -rf /var/lib/apt/lists/* \
    && curl --fail --location --retry 3 "$OSS_CAD_URL" --output /tmp/oss-cad-suite.tgz \
    && mkdir -p /opt/oss-cad-suite \
    && tar -xzf /tmp/oss-cad-suite.tgz -C /opt \
    && rm /tmp/oss-cad-suite.tgz

ENV OSS_CAD_SUITE_VERSION=${OSS_CAD_VERSION}
ENV PATH=/opt/oss-cad-suite/bin:${PATH}
ENV TRAMA_EDA_BACKEND=native
ENV TRAMA_EDA_TMPDIR=/tmp
ENV TMP=/tmp
ENV TEMP=/tmp
ENV TMPDIR=/tmp

WORKDIR /workspace

CMD ["bash"]
