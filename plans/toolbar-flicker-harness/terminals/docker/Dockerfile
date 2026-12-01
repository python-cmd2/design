FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
    procps less tmux xterm xvfb xdotool xfonts-base ncurses-bin ncurses-term >/dev/null && rm -rf /var/lib/apt/lists/*
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 UV_LINK_MODE=copy SETUPTOOLS_SCM_PRETEND_VERSION=4.5.0
