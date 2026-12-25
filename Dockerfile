# ==========================================
# Stage 1: Build Rust kokoro-cli synthesizer
# ==========================================
# Debian Trixie (glibc >= 2.38) is required by ort-sys prebuilt ONNX Runtime (__isoc23_strtol*)
FROM rust:1-trixie AS rust-builder
WORKDIR /app
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    build-essential \
    cmake \
    pkg-config \
    libasound2-dev \
    clang \
    libclang-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

# Clone the kokoro-rs compiler source using a pinned commit hash or tag.
# The default pin (aadcf4a30b4f8b88bdb30d204a6af32e662b6b71) corresponds to
# kokoro-rs version 0.3.0 on the ghchinoy/kokoro-rs repository.
ARG KOKORO_RS_REF=aadcf4a30b4f8b88bdb30d204a6af32e662b6b71
RUN git clone https://github.com/ghchinoy/kokoro-rs.git /app/kokoro-rs \
    && cd /app/kokoro-rs \
    && git checkout ${KOKORO_RS_REF}

# Clone pinned arda linguistic library in the builder stage so the Dockerfile is
# self-contained and the runtime stage does not need git. Temporarily pinned to
# ghchinoy/arda (branch `elvish-fixes`) while tracking digitaltolkien/arda#5.
ARG ARDA_REF=20d91fa7aefa84656bd38a855b743fcd8ebcb777
RUN git clone https://github.com/ghchinoy/arda.git /app/arda \
    && cd /app/arda \
    && git checkout ${ARDA_REF} \
    && rm -rf /app/arda/.git

WORKDIR /app/kokoro-rs
RUN cargo build --release --bin kokoro-cli

# ==========================================
# Stage 2: Final lightweight runner image
# ==========================================
FROM debian:trixie-slim
ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /app

# Install patched runtime dependencies
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    ffmpeg \
    curl \
    perl \
    bzip2 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy the compiled Rust kokoro-cli from stage 1
COPY --from=rust-builder /app/kokoro-rs/target/release/kokoro-cli /usr/local/bin/kokoro-cli

# Store Kokoro v1.0 model files in a shared directory readable by non-root user.
# Verified against GitHub release k2-fsa/sherpa-onnx@tts-models (updated 2026-10-26).
ENV XDG_DATA_HOME=/app/models
ENV KOKORO_MODEL_DIR=/app/models/kokoro/models/v1.0
ARG KOKORO_MODEL_URL=https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2
ARG KOKORO_MODEL_SHA256=60703707bc05ccd48d60e1eb723f38b07d6e474795a0b6a588d7220400e0f7a4
RUN mkdir -p "${KOKORO_MODEL_DIR}" /app/temp_audio \
    && curl -fsSL -o /tmp/kokoro.tar.bz2 "${KOKORO_MODEL_URL}" \
    && echo "${KOKORO_MODEL_SHA256}  /tmp/kokoro.tar.bz2" | sha256sum -c - \
    && tar -xjf /tmp/kokoro.tar.bz2 -C "${KOKORO_MODEL_DIR}" --strip-components=1 \
    && rm -f /tmp/kokoro.tar.bz2
COPY --from=rust-builder /app/kokoro-rs/assets/voices.json /app/models/kokoro/models/v1.0/voices.json

# Setup Python App dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --break-system-packages -r requirements.txt

# Copy Python App code and local modules
COPY . /app/pronouncing-elvish

# Copy pinned J.R.R. Tolkien arda linguistic library from builder stage
COPY --from=rust-builder /app/arda /app/pronouncing-elvish/arda

# Create dedicated non-root user
RUN useradd --create-home --uid 1001 --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app

# Configure runtime environment paths
ENV PRONOUNCING_ELVISH_PATH=/app/pronouncing-elvish
ENV ARDA_PATH=/app/pronouncing-elvish/arda
ENV KOKORO_CLI_PATH=/usr/local/bin/kokoro-cli
ENV KOKORO_WARM_WORKER=auto
ENV AUDIO_CACHE_DIR=/app/temp_audio

USER appuser

EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn pronouncing-elvish.g2p_service:app --host 0.0.0.0 --port \"${PORT:-8080}\""]
