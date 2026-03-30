FROM alpine:latest

# Install dependencies for building xerxes (gcc, make, libc-dev)
RUN apk add --no-cache build-base

# Copy the actual XERXES project
COPY ./XERXES /app/XERXES
WORKDIR /app/XERXES

# Compile xerxes
RUN gcc xerxes.c -o xerxes

# Keep container alive, or entrypoint
ENTRYPOINT ["./xerxes"]
CMD ["-h"]
