	/* Leave normal firmware load, DMA support, clocks and SE init
	 * unchanged. This immutable capability token merely records that the
	 * exact opted-in late-ID SE18 had valid I2C firmware BEFORE normal
	 * load and supports native FIFO; no PIO-only mode at boot. */
	if (of_property_read_bool(dev->of_node,"google,flame-abc-late-id")) {
		struct device_node *n=of_find_node_by_path("/soc@0/geniqup@cc0000/i2c@c84000");
		bool exact=n && n==dev->of_node &&
			of_machine_is_compatible("google,floral-sm8150");
		of_node_put(n);
		if (exact) gi2c->abc_late_marked=true;
		if (exact && proto==GENI_SE_I2C && !fifo_disable) {
			gi2c->abc_late_id=true;
			strscpy(gi2c->adap.name,"Geni-I2C Flame late FIFO",sizeof(gi2c->adap.name));
		}
	}
