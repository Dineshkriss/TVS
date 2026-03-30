# Build stage
FROM golang:1.22-alpine AS builder

RUN apk add --no-cache git
RUN git clone --depth=1 https://github.com/grafov/hulk.git /src/hulk \
    && cd /src/hulk \
    && go build -trimpath -ldflags="-s -w" -o /hulk hulk.go

# Runtime stage
FROM alpine:3.19

RUN addgroup -g 1001 appuser \
    && adduser -u 1001 -G appuser -H -D -s /sbin/nologin appuser

COPY --from=builder /hulk /hulk
RUN chmod 550 /hulk && chown root:appuser /hulk

USER appuser
ENTRYPOINT ["/hulk"]
