ARG DOCKER_CLI_IMAGE
ARG PYTHON_IMAGE
ARG NODE_IMAGE
FROM ${DOCKER_CLI_IMAGE} AS docker_cli
FROM ${PYTHON_IMAGE} AS control
COPY --from=docker_cli /usr/local/bin/docker /usr/bin/docker
RUN test -x /usr/local/bin/python3 && test -x /usr/bin/docker \
    && ln -sfn /usr/local/bin/python3 /usr/bin/python3
USER 0:0
WORKDIR /
# The exact root-protected release is mounted read-only at this fixed path.
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=3 \
  CMD ["/usr/bin/python3", "-ISB", "/var/lib/tnyx-control/trusted_launcher.py", "/var/lib/tnyx-control", "/var/lib/tnyx-owner-authority", "transport-health"]
ENTRYPOINT ["/usr/bin/python3"]
CMD ["-ISB", "/var/lib/tnyx-control/trusted_launcher.py", "/var/lib/tnyx-control", "/var/lib/tnyx-owner-authority", "transport-watchdog"]

FROM ${NODE_IMAGE} AS worker
ENV COREPACK_HOME=/opt/corepack
RUN mkdir -p /opt/corepack && corepack prepare pnpm@10.34.10 --activate && corepack enable \
    && chmod -R a+rX /opt/corepack \
    && test "$(pnpm --version)" = 10.34.10
ENV COREPACK_ENABLE_NETWORK=0
USER 1000:1000
WORKDIR /workspace
