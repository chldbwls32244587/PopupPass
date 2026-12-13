FROM docker.io/choiyujin20130613/popup-qr:0.1.4-dbpool
ARG RUNTIME_USER
USER 0
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*
USER ${RUNTIME_USER}
