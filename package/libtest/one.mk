# Make one library, or program (see Makefile)
ifneq ($(SHARED_LIB),)
all: $(LIB_NAME).a
CFLAGS += $(LIBC_CFLAGS)
include $(BUILD_HELPERS)/Makefile.common
else
include $(BUILD_HELPERS)/Makefile.user
endif
