from pathlib import Path
W=Path("work")
def rep(p,a,b):
 f=W/p;s=f.read_text()
 assert s.count(a)==1,(p,s.count(a),a[:80])
 f.write_text(s.replace(a,b,1))
rep("Makefile", "obj-$(CONFIG_VIDEO_QCOM_CAMSS) += qcom-camss.o", "# Trace header generated in the source directory.\nCFLAGS_camss-vfe-17x.o += -I$(src)\n\nobj-$(CONFIG_VIDEO_QCOM_CAMSS) += qcom-camss.o")
rep("camss-csid.h","#include <linux/interrupt.h>","#include <linux/interrupt.h>\n#include <linux/spinlock_types.h>")
rep("camss-csid.h","struct csid_device;","struct csid_device;\nstruct camss_flame_ticks;")
rep("camss-csid.h","\tstruct completion reset_complete;","\tstruct completion reset_complete;\n\t/* Protect read-only cross-IRQ timestamp sampling from clock shutdown. */\n\tspinlock_t flame_timing_lock;\n\tbool flame_timing_powered;\n\tu8 flame_timing_streams;")
# Declare helper after csid_device definition, before existing declarations.
rep("camss-csid.h","\tconst struct csid_subdev_resources *res;\n};","\tconst struct csid_subdev_resources *res;\n};\n\nint camss_csid_flame_timing_read(struct csid_device *csid, unsigned int rdi,\n\t\t\t\tstruct camss_flame_ticks *ticks);")
rep("camss-csid.c","\tcsid->res = &res->csid;","\tcsid->res = &res->csid;\n\tspin_lock_init(&csid->flame_timing_lock);")
rep("camss-csid.c","\t\tcsid->res->hw_ops->hw_version(csid);\n\t} else {\n\t\tdisable_irq(csid->irq);","""		csid->res->hw_ops->hw_version(csid);
		if (camss->res->version == CAMSS_8150) {
			unsigned long flags;

			spin_lock_irqsave(&csid->flame_timing_lock, flags);
			csid->flame_timing_powered = true;
			spin_unlock_irqrestore(&csid->flame_timing_lock, flags);
		}
	} else {
		/* A VFE IRQ may be sampling CSID. Invalidate and wait for its
		 * bounded reads before disabling clocks or releasing the domain.
		 */
		if (camss->res->version == CAMSS_8150) {
			unsigned long flags;

			spin_lock_irqsave(&csid->flame_timing_lock, flags);
			csid->flame_timing_powered = false;
			csid->flame_timing_streams = 0;
			spin_unlock_irqrestore(&csid->flame_timing_lock, flags);
		}
		disable_irq(csid->irq);""")
rep("camss-csid.c","\tif (csid->phy.need_vc_update) {\n\t\tcsid->res->hw_ops->configure_stream(csid, enable);\n\t\tcsid->phy.need_vc_update = false;\n\t}\n\n\treturn 0;","""	if (!enable && csid->camss->res->version == CAMSS_8150) {
		unsigned long flags;

		spin_lock_irqsave(&csid->flame_timing_lock, flags);
		csid->flame_timing_streams = 0;
		spin_unlock_irqrestore(&csid->flame_timing_lock, flags);
	}
	if (csid->phy.need_vc_update) {
		csid->res->hw_ops->configure_stream(csid, enable);
		csid->phy.need_vc_update = false;
	}
	if (enable && csid->camss->res->version == CAMSS_8150) {
		unsigned long flags;

		spin_lock_irqsave(&csid->flame_timing_lock, flags);
		if (csid->flame_timing_powered && !csid->testgen.enabled)
			csid->flame_timing_streams = csid->phy.en_vc;
		spin_unlock_irqrestore(&csid->flame_timing_lock, flags);
	}

	return 0;""")
rep("camss-csid-gen2.c",'#include "camss.h"','#include "camss.h"\n#include "camss-flame-timing.h"')
rep("camss-csid-gen2.c","static int csid_configure_testgen_pattern",'''/*
 * Google stock SM8150 CSID175 / lite175 register tables (cam_ife_csid175.h
 * and cam_ife_csid_lite17x.h) provide 64-bit QTimer latches at RDI_CFG0+0x90
 * through +0xac. gen2 already enables timestamp and POST_IRQ strobe.
 * Sample only existing latches; no new interrupts, writes or strobe changes.
 */
static bool csid_timing_read64(struct csid_device *csid, unsigned int low,
			       u64 *value)
{
	unsigned int i;

	for (i = 0; i < 3; i++) {
		u32 high1 = readl(csid->base + low + 4);
		u32 lo = readl(csid->base + low);
		u32 high2 = readl(csid->base + low + 4);

		if (high1 == high2) {
			*value = ((u64)high1 << 32) | lo;
			return true;
		}
	}

	return false;
}

static bool csid_timing_read_once(struct csid_device *csid, unsigned int base,
				 struct camss_flame_ticks *v)
{
	return csid_timing_read64(csid, base, &v->sof_curr) &&
	       csid_timing_read64(csid, base + 8, &v->sof_prev) &&
	       csid_timing_read64(csid, base + 16, &v->eof_curr) &&
	       csid_timing_read64(csid, base + 24, &v->eof_prev);
}

int camss_csid_flame_timing_read(struct csid_device *csid, unsigned int rdi,
				struct camss_flame_ticks *ticks)
{
	struct camss_flame_ticks a, b;
	unsigned long flags;
	unsigned int base, i;
	int ret = -ENODATA;

	if (csid->camss->res->version != CAMSS_8150 ||
	    csid->res->hw_ops != &csid_ops_gen2 ||
	    rdi >= (csid_is_lite(csid) ? 4 : 3))
		return -EINVAL;
	base = CSID_RDI_CFG0(rdi) + 0x90;

	/* Caller holds VFE output_lock. No CSID power/stream path takes that
	 * lock while holding flame_timing_lock.
	 */
	spin_lock_irqsave(&csid->flame_timing_lock, flags);
	if (!csid->flame_timing_powered || !(csid->flame_timing_streams & BIT(rdi)))
		goto out;
	ret = -EAGAIN;
	for (i = 0; i < 2; i++) {
		if (!csid_timing_read_once(csid, base, &a) ||
		    !csid_timing_read_once(csid, base, &b))
			continue;
		/* Reject a latch transition during sampling even if each
		 * individual high/low/high read is successful.
		 */
		if (a.sof_curr != b.sof_curr || a.sof_prev != b.sof_prev ||
		    a.eof_curr != b.eof_curr || a.eof_prev != b.eof_prev)
			continue;
		*ticks = b;
		ret = 0;
		break;
	}
out:
	spin_unlock_irqrestore(&csid->flame_timing_lock, flags);
	return ret;
}

static int csid_configure_testgen_pattern''')
rep("camss-vfe.h","#include \"camss-vfe-gen1.h\"","#include \"camss-vfe-gen1.h\"\n#include \"camss-flame-timing.h\"\n\nstruct csid_device;")
rep("camss-vfe.h","\tunsigned int sequence;","\tunsigned int sequence;\n\t/* Optional tracing-only graph binding; under vfe->output_lock. */\n\tstruct csid_device *flame_timing_csid;\n\tu8 flame_timing_rdi;\n\tstruct camss_flame_pair_state flame_timing_pair;")
rep("camss-vfe-17x.c",'#include "camss-vfe.h"','#include "camss-vfe.h"\n#include <linux/of.h>\n#include <clocksource/arm_arch_timer.h>\n\n#define CREATE_TRACE_POINTS\n#include "camss-flame-timing-trace.h"')
rep("camss-vfe-17x.c","/*\n * vfe_enable - Enable streaming on VFE line","""/* Bind the actual enabled VFE sink -> CSID source pad and real IMX363
 * sensor while the media graph is in use, outside IRQ context.
 * Default trace disabled: does not traverse the graph or read new MMIO.
 */
static void flame_timing_bind(struct vfe_line *line)
{
	struct vfe_device *vfe = to_vfe(line);
	struct camss *camss = vfe->camss;
	struct media_pad *sensor, *source;
	struct v4l2_subdev *sd;
	struct csid_device *csid = NULL;
	unsigned int i, rdi;
	unsigned long flags;

	if (!trace_rdi_timing_enabled() || camss->res->version != CAMSS_8150 ||
	    line->id > VFE_LINE_RDI2 ||
	    !of_machine_is_compatible("google,floral-sm8150"))
		return;
	sensor = camss_find_sensor_pad(&line->subdev.entity);
	if (!sensor)
		return;
	sd = media_entity_to_v4l2_subdev(sensor->entity);
	if (!sd->dev ||
	    !of_device_is_compatible(sd->dev->of_node, "google,flame-imx363"))
		return;
	source = media_pad_remote_pad_first(&line->pads[MSM_VFE_PAD_SINK]);
	if (!source || source->index < MSM_CSID_PAD_FIRST_SRC)
		return;
	rdi = source->index - MSM_CSID_PAD_FIRST_SRC;
	for (i = 0; i < camss->res->csid_num; i++)
		if (source->entity == &camss->csid[i].subdev.entity) {
			csid = &camss->csid[i];
			break;
		}
	if (!csid || rdi >= (csid_is_lite(csid) ? 4 : 3))
		return;

	spin_lock_irqsave(&vfe->output_lock, flags);
	line->output.flame_timing_csid = csid;
	line->output.flame_timing_rdi = rdi;
	line->output.flame_timing_pair = (struct camss_flame_pair_state) {};
	spin_unlock_irqrestore(&vfe->output_lock, flags);
}

static void flame_timing_unbind(struct vfe_line *line)
{
	struct vfe_device *vfe = to_vfe(line);
	unsigned long flags;

	if (vfe->camss->res->version != CAMSS_8150)
		return;
	spin_lock_irqsave(&vfe->output_lock, flags);
	line->output.flame_timing_csid = NULL;
	spin_unlock_irqrestore(&vfe->output_lock, flags);
}

static int flame_vfe_disable(struct vfe_line *line)
{
	/* Invalidate before common disable, especially its error paths. */
	flame_timing_unbind(line);
	return vfe_disable(line);
}

/*
 * vfe_enable - Enable streaming on VFE line""")
rep("camss-vfe-17x.c","\tret = vfe_enable_output_v2(line);","\tflame_timing_bind(line);\n\tret = vfe_enable_output_v2(line);")
rep("camss-vfe-17x.c","error_enable_output:\n\tvfe_put_output(line);","error_enable_output:\n\tflame_timing_unbind(line);\n\tvfe_put_output(line);")
rep("camss-vfe-17x.c","\tstruct vfe_line *line = &vfe->line[vfe->wm_output_map[wm]];\n\tstruct camss_buffer *ready_buf;","\tstruct vfe_line *line;\n\tstruct camss_buffer *ready_buf;")
rep("camss-vfe-17x.c","\tu32 index;\n\tu64 ts = ktime_get_ns();","\tu32 index;\n\tu64 ts = ktime_get_ns();\n\tstruct camss_flame_timing_sample sample = {};\n\tbool emit = false;")
rep("camss-vfe-17x.c","\tif (vfe->wm_output_map[wm] == VFE_LINE_NONE) {","\tif (wm >= MSM_VFE_IMAGE_MASTERS_NUM ||\n\t    vfe->wm_output_map[wm] == VFE_LINE_NONE ||\n\t    vfe->wm_output_map[wm] >= vfe->res->line_num) {")
rep("camss-vfe-17x.c","\toutput = &vfe->line[vfe->wm_output_map[wm]].output;\n\n\tready_buf", "\tline = &vfe->line[vfe->wm_output_map[wm]];\n\toutput = &line->output;\n\n\tready_buf")
rep("camss-vfe-17x.c","\tready_buf->vb.sequence = output->sequence++;\n\n\tindex = 0;","""	ready_buf->vb.sequence = output->sequence++;

	if (output->flame_timing_csid && trace_rdi_timing_enabled()) {
		struct csid_device *csid = output->flame_timing_csid;

		sample.vfe = vfe->id;
		sample.line = line->id;
		sample.wm = wm;
		sample.csid = csid->id;
		sample.rdi = output->flame_timing_rdi;
		sample.sequence = ready_buf->vb.sequence;
		sample.vfe_eof_monotonic_ns = ts;
		sample.host_boot_before_ns = ktime_get_boottime_ns();
		sample.host_counter_before = arch_timer_read_counter();
		sample.read_error = camss_csid_flame_timing_read(csid, sample.rdi,
							       &sample.raw);
		sample.host_counter_after = arch_timer_read_counter();
		sample.host_boot_after_ns = ktime_get_boottime_ns();
		if (!sample.read_error)
			sample.pair = camss_flame_pair(&sample.raw, &output->flame_timing_pair,
						      sample.sequence,
						      &sample.candidate_sof,
						      &sample.candidate_eof);
		else
			output->flame_timing_pair = (struct camss_flame_pair_state) {};
		emit = true;
	}

	index = 0;""")
rep("camss-vfe-17x.c","\tspin_unlock_irqrestore(&vfe->output_lock, flags);\n\n\tvb2_buffer_done(&ready_buf->vb.vb2_buf, VB2_BUF_STATE_DONE);","\tspin_unlock_irqrestore(&vfe->output_lock, flags);\n\n\tif (emit)\n\t\ttrace_rdi_timing(&sample);\n\tvb2_buffer_done(&ready_buf->vb.vb2_buf, VB2_BUF_STATE_DONE);")
rep("camss-vfe-17x.c","\t.vfe_disable = vfe_disable,","\t.vfe_disable = flame_vfe_disable,")
