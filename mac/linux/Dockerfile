# Makes the small Linux that runs inside the Mac app: a kernel, a first step that finds the disk, and a read only disk.
# It runs nothing made for the Mac's processor, so it builds on any computer with Docker. mac/build linux runs it.
FROM --platform=$BUILDPLATFORM alpine:3.23 AS build
RUN apk add -q squashfs-tools kmod cpio zstd
RUN mkdir -p /root-fs && apk --arch aarch64 --root /root-fs --initdb --no-scripts --keys-dir /usr/share/apk/keys/aarch64 \
      -X https://dl-cdn.alpinelinux.org/alpine/v3.25/main -X https://dl-cdn.alpinelinux.org/alpine/v3.25/community \
      add -q busybox-static docker-engine docker-cli docker-cli-compose iptables e2fsprogs socat linux-virt
COPY mac/linux/first mac/linux/start mac/linux/stop mac/linux/control /
RUN set -e; r=/root-fs; version=$(ls $r/lib/modules); \
    # the kernel, which macOS wants unpacked
    offset=$(od -An -tu4 -j8 -N4 $r/boot/vmlinuz-virt); size=$(od -An -tu4 -j12 -N4 $r/boot/vmlinuz-virt); \
    tail -c +$((offset+1)) $r/boot/vmlinuz-virt | head -c $((size)) | gunzip > /kernel; \
    # the first step: busybox, and what is needed to open the disk
    mkdir -p /first-fs/bin /first-fs/modules /first-fs/dev /first-fs/proc /first-fs/sys /first-fs/disk; \
    cp $r/bin/busybox.static /first-fs/bin/busybox; cp /first /first-fs/init; \
    depmod -b $r $version; n=10; \
    for m in virtio_blk squashfs; do modprobe -d $r -S $version -D $m | grep -o '/[^ ]*\.ko[^ ]*' ; done | awk '!s[$0]++' > /order; \
    while read -r f; do case $f in *.gz) gunzip -c $f ;; *.zst) zstd -dqc $f ;; *) cat $f ;; esac > /first-fs/modules/$n-$(basename $f | sed 's/\.ko.*//').ko; n=$((n+1)); done < /order; \
    ls -l /first-fs/modules; \
    # the disk. No scripts of the packages ran, so make what they would have made
    rm -rf $r/boot $r/var/cache $r/lib/apk $r/usr/share/man; \
    for c in $(busybox --list); do for d in bin sbin usr/bin usr/sbin; do [ -e $r/$d/$c ] || [ -L $r/$d/$c ] && continue 2; done; ln -s /bin/busybox $r/bin/$c; done; \
    cat $r/usr/share/ca-certificates/mozilla/*.crt > $r/etc/ssl/certs/ca-certificates.crt; \
    rm -rf $r/var/run; ln -s /run $r/var/run; ln -sf /run/resolv.conf $r/etc/resolv.conf; \
    mkdir -p $r/data $r/novum $r/run $r/tmp $r/proc $r/sys $r/dev; \
    install -m 755 /start /stop /control $r/sbin/
ARG LEVEL=19
COPY compose.yaml /root-fs/novum/
COPY core /root-fs/novum/core
COPY --from=images / /root-fs/novum/images/
RUN cd /first-fs && find . | cpio -o -H newc -R 0:0 --quiet | gzip -9 > /first.gz && \
    mksquashfs /root-fs /system.img -comp zstd -Xcompression-level ${LEVEL} -all-root -noappend -quiet -no-progress && ls -l /kernel /first.gz /system.img

FROM scratch
COPY --from=build /kernel /first.gz /system.img /
