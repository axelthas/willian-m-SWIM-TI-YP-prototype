FROM ubuntu:26.04@sha256:b7f48194d4d8b763a478a621cdc81c27be222ba2206ca3ca6bc42b49685f3d9e

LABEL maintainer="SWIM EUROCONTROL <http://www.eurocontrol.int>"

RUN apt-get update --fix-missing && apt-get upgrade -y && \
    apt-get install -y dialog apt-utils && DEBIAN_FRONTEND=noninteractive apt-get install -y \
    gcc g++ cmake cmake-curses-gui uuid-dev \
    libssl-dev libsasl2-2 libsasl2-dev libsasl2-modules swig \
    python3 python3-dev python3-pip python3-venv ruby-dev python3-qpid-proton \
    build-essential vim tree netcat-openbsd pkg-config openssl libssl-dev \
    libffi-dev python3-gevent gunicorn git

COPY env_update.sh /usr/bin/env_update

RUN chmod +x /usr/bin/env_update
