# Build environment for BFOS under buildsyspp.
#
# The i686-elf and x86_64-elf cross toolchains are built with crosstool-ng from
# toolchain/i686-elf.config and toolchain/x86_64-elf.config. Put
# the resulting toolchain-*.tar.xz in docker/toolchains/ before building this image.
FROM sparlane/toolchain-base:latest

USER root

RUN apt-get update && apt-get install -y --no-install-recommends \
	nasm \
	gcc-multilib g++-multilib \
	grub-common grub-pc-bin xorriso mtools dosfstools e2fsprogs \
	qemu-system-x86 \
	lua-check shellcheck \
	&& rm -rf /var/lib/apt/lists/*

COPY toolchains/ /toolchains/
RUN set -e; \
	for f in /toolchains/*.tar.xz; do tar -xf "$f" -C /; done; \
	rm -rf /toolchains; \
	for d in /usr/toolchain/*; do \
		for f in "$d"/bin/*; do ln -sf "$f" /usr/bin/; done; \
	done; \
	i686-elf-gcc --version; x86_64-elf-gcc --version

COPY entrypoint /usr/local/bin/entrypoint
ENTRYPOINT [ "/usr/local/bin/entrypoint" ]
CMD [ "/bin/bash" ]
