/* Exact late owner permits only fixed register 0x00 byte-data read,
	 * no writes, large/DMA-safe messages, PEC or any GPI path.
	 * Other GENI controllers and other addresses are unmodified. */
	if (gi2c->abc_late_marked) {
		for (i=0;i<num;i++)
			if (msgs[i].addr==0x66) abc_id=true;
		if (abc_id && (!gi2c->abc_late_id ||
		    !flame_abc_id_xfer_allowed(adap,msgs,num))) return -EPERM;
		if (abc_id && (num!=2 || msgs[0].addr!=0x66 ||
		    msgs[1].addr!=0x66 || msgs[0].flags ||
		    msgs[1].flags!=I2C_M_RD || msgs[0].len!=1 ||
		    msgs[1].len!=1 || !msgs[0].buf || !msgs[1].buf ||
		    msgs[0].buf[0])) return -EPROTO;
	}
