FROM alpine:3.19

RUN apk add --no-cache apache2-utils \
    && addgroup -S appgroup \
    && adduser -S appuser -G appgroup

USER appuser
WORKDIR /home/appuser

ENTRYPOINT ["ab"]
CMD ["-h"]	

