obj-m += flame_venus_gate.o
ccflags-y += -Werror
# Only use DIRECT=1 against a matched experimental kernel that selected OF_DYNAMIC.
ifeq ($(DIRECT),1)
ccflags-y += -DFLAME_VENUS_DIRECT
endif
