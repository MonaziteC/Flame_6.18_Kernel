static int flame_sm8150_codec_masks(const u32 *data, u32 words, u32 props,
				   u32 *mask, u32 *enc_mask)
{
	if (!props || props > words)
		return -EINVAL;
	while (props--) {
		u32 id, skip;
		if (!words)
			return -EINVAL;
		id = *data++;
		words--;
		switch (id) {
		case HFI_PROPERTY_PARAM_CODEC_SUPPORTED:
			if (words < 2 || props > words - 2)
				return -EINVAL;
			*mask = data[0];
			*enc_mask = data[1]; /* exact stock HFI4 word, observation only */
			return 0;
		case HFI_PROPERTY_PARAM_MAX_SESSIONS_SUPPORTED:
			skip = 1;
			break;
		case HFI_PROPERTY_PARAM_PROPERTIES_SUPPORTED:
			if (!words || data[0] >= words)
				return -EINVAL;
			skip = 1 + data[0];
			break;
		default:
			return -ENODATA;
		}
		if (skip > words)
			return -EINVAL;
		data += skip;
		words -= skip;
	}
	return -ENODATA;
}

