# Standalone build. The motor source is chosen independently of the frontend.
MOTORS_FORK ?= Lu-Fi
WS ?= 0
WS_TLS ?= 0
ifeq ($(MOTORS_FORK),Lu-Fi)
MOTORS_REV := c257c2d18cfc053f82d9b03948151490ab6d59d7
else
$(error This MC510 package is qualified for the Lu-Fi source only)
endif
ifneq ($(WS):$(WS_TLS),0:0)
$(error WebSocket is excluded from the MC510 test)
endif
ONVIF_REV := 2b65ea09b58779584f8d0f6fba3cea944d304907
export MOTORS_FORK MOTORS_REV ONVIF_REV WS WS_TLS
.PHONY: all daemon
all:
	sh ./build.sh

daemon:
	sh ./build.sh daemon
