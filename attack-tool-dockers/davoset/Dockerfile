FROM alpine:latest

# Install perl and LWP::UserAgent module which DAVOSET needs
RUN apk add --no-cache perl perl-libwww

# Copy the actual DAVOSET project
COPY ./DAVOSET /app/DAVOSET
WORKDIR /app/DAVOSET

# Make it executable
RUN chmod +x davoset.pl

# Keep container alive, or entrypoint
ENTRYPOINT ["perl", "davoset.pl"]
CMD ["-h"]
