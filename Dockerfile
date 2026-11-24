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
# The default pin (5b7924d97e1ecc6bdf3614c20e1f0a2c5714a1de) corresponds to
# kokoro-rs version 0.2.0 on the ghchinoy/kokoro-rs repository.
ARG KOKORO_RS_REF=5b7924d97e1ecc6bdf3614c20e1f0a2c5714a1de
RUN git clone https://github.com/ghchinoy/kokoro-rs.git /app/kokoro-rs \
    && cd /app/kokoro-rs \
    && git checkout ${KOKORO_RS_REF}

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

# Store Kokoro v1.0 model files in a shared XDG data directory readable by non-root user
ENV XDG_DATA_HOME=/app/models
RUN mkdir -p /app/models /app/temp_audio && kokoro-cli setup

# Setup Python App dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --break-system-packages -r requirements.txt

# Copy Python App code and local modules
COPY . /app/pronouncing-elvish

# Copy J.R.R. Tolkien arda linguistic library dependency (staged by Makefile deploy-backend)
COPY arda /app/pronouncing-elvish/arda

# Create dedicated non-root user
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app

# Configure runtime environment paths
ENV PRONOUNCING_ELVISH_PATH=/app/pronouncing-elvish
ENV ARDA_PATH=/app/pronouncing-elvish/arda
ENV KOKORO_CLI_PATH=/usr/local/bin/kokoro-cli
ENV AUDIO_CACHE_DIR=/app/temp_audio

USER appuser

EXPOSE 8080
CMD ["uvicorn", "pronouncing-elvish.g2p_service:app", "--host", "0.0.0.0", "--port", "8080"]
