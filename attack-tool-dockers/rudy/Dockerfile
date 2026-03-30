# ---------- Builder Stage ----------
FROM golang:1.25-alpine AS builder

WORKDIR /build

RUN apk add --no-cache git

RUN go install github.com/darkweak/rudy/cmd/rudy@latest

# ---------- Runtime Stage ----------
FROM alpine:3.19

# Create non-root user
RUN addgroup -S appgroup \
    && adduser -S appuser -G appgroup

WORKDIR /home/appuser

# Copy compiled binary only
COPY --from=builder /go/bin/rudy /usr/local/bin/rudy

USER appuser

ENTRYPOINT ["rudy"]
CMD ["--help"]
