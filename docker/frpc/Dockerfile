# frpc image built from the official release (multi-arch).
# The build workflow (build-image.yml) builds this on amd64 + arm64
# natively and merges the digests into one multi-arch manifest.
FROM alpine:3.19
ARG TARGETARCH
ARG FRP_VERSION=0.69.1
RUN apk add --no-cache ca-certificates wget \
    && wget -q "https://github.com/fatedier/frp/releases/download/v${FRP_VERSION}/frp_${FRP_VERSION}_linux_${TARGETARCH}.tar.gz" -O /tmp/frp.tar.gz \
    && tar -xzf /tmp/frp.tar.gz -C /tmp \
    && mv "/tmp/frp_${FRP_VERSION}_linux_${TARGETARCH}/frpc" /usr/local/bin/frpc \
    && rm -rf /tmp/frp.tar.gz "/tmp/frp_${FRP_VERSION}_linux_${TARGETARCH}" \
    && apk del wget
ENTRYPOINT ["frpc"]
