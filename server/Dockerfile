# discstream server image
#
# MakeMKV is NOT part of this repository. It is taken from the public jlesage/makemkv image at
# build time, and you activate it with your own key (or the public beta key), see README.
# 1.18.4 (jlesage v26.08.2) is the tested version.
ARG MAKEMKV_IMAGE=jlesage/makemkv:v26.08.2
FROM ${MAKEMKV_IMAGE} AS makemkv

FROM debian:trixie-slim
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
      python3 python3-fusepy libfuse2t64 fuse3 samba samba-common-bin mount ca-certificates binutils curl wget >/dev/null \
 && rm -rf /var/lib/apt/lists/* \
 && echo user_allow_other >> /etc/fuse.conf
# DVD support (optional): libdvdcss is built from VideoLAN sources by libdvd-pkg (Debian contrib)
ARG WITH_DVDCSS=1
RUN if [ "$WITH_DVDCSS" = 1 ]; then \
      sed -i 's/^Components: main$/Components: main contrib/' /etc/apt/sources.list.d/debian.sources && \
      apt-get update -qq && echo "libdvd-pkg libdvd-pkg/first-install note" | debconf-set-selections && \
      DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends libdvdread8t64 libdvd-pkg >/dev/null && \
      DEBIAN_FRONTEND=noninteractive dpkg-reconfigure -f noninteractive libdvd-pkg >/dev/null && \
      rm -rf /var/lib/apt/lists/*; fi
COPY --from=makemkv /opt/makemkv /opt/makemkv
RUN ln -sf /opt/makemkv/bin/makemkvcon /usr/bin/makemkvcon
COPY discstream /app/discstream
COPY start.sh /app/start.sh
COPY smb.conf /etc/samba/smb.conf
RUN chmod +x /app/start.sh
ENV HOME=/config PYTHONPATH=/app
EXPOSE 8197 445
CMD ["/app/start.sh"]
