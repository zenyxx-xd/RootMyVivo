obj-m += dfroot.o

# Size first: this ko is written into the page cache page by page through the
# exploit primitive, so every byte counts. -Os shrinks the code, and dropping
# the unwind tables removes .eh_frame, which a module never uses.
CFLAGS_dfroot.o := -Os -fno-asynchronous-unwind-tables -fno-unwind-tables

all:
	$(MAKE) -C $(KDIR) M=$(CURDIR) \
		ARCH=arm64 \
		LLVM=1 \
		modules

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) \
		ARCH=arm64 \
		LLVM=1 \
		clean
	rm -f dfroot.lds

.PHONY: all clean