# ==========================================
# Stage 1: Build Rust kokoro-cli synthesizer
# ==========================================
FROM rust:latest AS rust-builder
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    cmake \
    pkg-config \
    libasound2-dev \
    clang \
    libclang-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

# Clone the kokoro-rs compiler source
RUN git clone https://github.com/ghchinoy/kokoro-rs.git /app/kokoro-rs || \
    git clone https://github.com/huggingface/kokoro-rs.git /app/kokoro-rs

WORKDIR /app/kokoro-rs
RUN cargo build --release

# ==========================================
# Stage 2: Final lightweight runner image
# ==========================================
FROM python:3.11-slim-bookworm
WORKDIR /app

# Install runtime dependencies (e.g. ffmpeg for audio handling)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy the compiled Rust kokoro-cli from stage 1
COPY --from=rust-builder /app/kokoro-rs/target/release/kokoro-cli /usr/local/bin/kokoro-cli

# Setup Python App dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy Python App code and local modules
COPY . /app/pronouncing-elvish

# Copy J.R.R. Tolkien arda linguistic library dependency (assuming local workspace structure or relative bundle)
# Note: Google Cloud Build handles copying from parent level, or the user can link it.
# We fall back to a local vendor directory or mount.
COPY arda /app/digital-jrrt/arda

# Configure runtime environment paths
ENV PRONOUNCING_ELVISH_PATH=/app/pronouncing-elvish
ENV ARDA_PATH=/app/digital-jrrt/arda
ENV KOKORO_CLI_PATH=/usr/local/bin/kokoro-cli
ENV AUDIO_CACHE_DIR=/app/temp_audio

EXPOSE 8080
CMD ["uvicorn", "pronouncing-elvish.g2p_service:app", "--host", "0.0.0.0", "--port", "8080"]
