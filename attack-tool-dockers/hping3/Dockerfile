FROM alpine:latest

# Install hping3
# In alpine, it's available in testing repos but usually easier to build or use 
# ubuntu if we want reliable networking binaries, but Alpine's network tools can suffice
RUN apk add --no-cache hping3

ENTRYPOINT ["hping3"]
CMD ["-h"]
