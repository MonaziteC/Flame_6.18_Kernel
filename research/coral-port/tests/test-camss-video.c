
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define ENOIOCTLCMD 515
#define MEDIA_PAD_FL_SINK 1
#define VB2_BUF_STATE_QUEUED 7
#define VB2_BUF_STATE_ERROR 8
struct media_entity; struct media_pad {int flags;struct media_entity *entity;struct media_pad *remote;};
struct v4l2_subdev;
struct media_entity {unsigned num_pads; struct media_pad *pads;struct v4l2_subdev *subdev;};
struct v4l2_subdev {struct media_entity entity;int id;bool active;};
struct video_device {struct media_entity entity;};
struct camss {void *dev;};
struct camss_video;
struct vb2_queue {struct camss_video *p;};
struct ops {void(*flush_buffers)(struct camss_video*,int);};
struct camss_video {struct camss *camss;struct video_device vdev;struct ops *ops;};
static struct camss_video v;static struct camss cam;static struct vb2_queue q={&v};
static struct v4l2_subdev subs[18];static struct media_pad pads[19];
static int seq[100],steps,start_fail,stop_fail,skip,pipeline,flushes,last_state,alloc_fail,fmt_fail,tests;
#define vb2_get_drv_priv(q) ((q)->p)
#define media_pad_remote_pad_first(p) ((p)->remote)
#define is_media_entity_v4l2_subdev(e) ((e)->subdev!=NULL)
#define media_entity_to_v4l2_subdev(e) ((e)->subdev)
#define v4l2_subdev_call(sd,video,s_stream,enable) call(sd,enable)
static void dev_err(void *dev,const char *fmt,...){(void)dev;(void)fmt;}
static int call(struct v4l2_subdev *sd,int enable){
 assert(steps<100);seq[steps++]=(enable?100:200)+sd->id;
 if(sd->id==skip)return -ENOIOCTLCMD;
 if(enable){if(sd->id==start_fail)return -EIO; assert(!sd->active);sd->active=true;}
 else{if(sd->id==stop_fail)return -EIO;assert(sd->active);sd->active=false;}
 return 0;
}
static int video_device_pipeline_alloc_start(struct video_device *vdev){assert(vdev==&v.vdev&&!pipeline);if(alloc_fail)return -ENOMEM;pipeline=1;return 0;}
static void video_device_pipeline_stop(struct video_device *vdev){assert(vdev==&v.vdev&&pipeline);pipeline=0;}
static int video_check_format(struct camss_video *video){assert(video==&v);return fmt_fail?-EINVAL:0;}
static void flush(struct camss_video *video,int state){assert(video==&v&&!pipeline);last_state=state;flushes++;}
static struct ops o={.flush_buffers=flush};
static void fresh(int n){
 assert(n<=18);memset(&v,0,sizeof(v));memset(subs,0,sizeof(subs));memset(pads,0,sizeof(pads));
 v.camss=&cam;v.ops=&o;v.vdev.entity=(struct media_entity){.num_pads=1,.pads=&pads[0]};
 pads[0]=(struct media_pad){.flags=MEDIA_PAD_FL_SINK,.entity=&v.vdev.entity,.remote=&pads[1]};
 for(int i=0;i<n;i++){subs[i].id=i;subs[i].entity=(struct media_entity){.num_pads=1,.pads=&pads[i+1],.subdev=&subs[i]};
 pads[i+1]=(struct media_pad){.flags=i+1<n?MEDIA_PAD_FL_SINK:0,.entity=&subs[i].entity,.remote=i+1<n?&pads[i+2]:NULL};}
 steps=pipeline=flushes=last_state=alloc_fail=fmt_fail=0;start_fail=stop_fail=skip=-1;
}
#define CAMSS_VIDEO_MAX_STREAM_SUBDEVS 16

static int video_collect_subdevs(struct video_device *vdev,
				struct v4l2_subdev **subdevs,
				unsigned int *num)
{
	struct media_entity *entity = &vdev->entity;
	struct media_pad *pad;
	struct v4l2_subdev *subdev;
	unsigned int i;

	*num = 0;
	while (1) {
		if (!entity->num_pads || !entity->pads)
			return -ENOLINK;
		pad = &entity->pads[0];
		if (!(pad->flags & MEDIA_PAD_FL_SINK))
			break;

		pad = media_pad_remote_pad_first(pad);
		if (!pad || !is_media_entity_v4l2_subdev(pad->entity))
			return -ENOLINK;

		entity = pad->entity;
		subdev = media_entity_to_v4l2_subdev(entity);
		if (*num == CAMSS_VIDEO_MAX_STREAM_SUBDEVS)
			return -ELOOP;
		for (i = 0; i < *num; i++)
			if (subdevs[i] == subdev)
				return -ELOOP;
		subdevs[(*num)++] = subdev;
	}
	return 0;
}

static int video_start_streaming(struct vb2_queue *q, unsigned int count)
{
	struct camss_video *video = vb2_get_drv_priv(q);
	struct video_device *vdev = &video->vdev;
	struct v4l2_subdev *subdevs[CAMSS_VIDEO_MAX_STREAM_SUBDEVS];
	unsigned int num, started = 0, i;
	int ret;

	ret = video_device_pipeline_alloc_start(vdev);
	if (ret < 0) {
		dev_err(video->camss->dev, "Failed to start media pipeline: %d\n",
			ret);
		goto flush_buffers;
	}

	ret = video_check_format(video);
	if (ret < 0)
		goto error;

	ret = video_collect_subdevs(vdev, subdevs, &num);
	if (ret)
		goto error;

	for (i = 0; i < num; i++) {
		struct v4l2_subdev *subdev = subdevs[i];

		ret = v4l2_subdev_call(subdev, video, s_stream, 1);
		if (ret == -ENOIOCTLCMD)
			continue;
		if (ret < 0)
			goto unwind;
		/* Nothing is added until its own start has succeeded. */
		subdevs[started++] = subdev;
	}

	return 0;

unwind:
	/* Reverse only the successful starts. Do not force a failed
	 * subdev to retry or issue another start/stop after its error.
	 */
	while (started) {
		int stop_ret;

		stop_ret = v4l2_subdev_call(subdevs[--started], video, s_stream, 0);
		if (stop_ret && stop_ret != -ENOIOCTLCMD)
			dev_err(video->camss->dev,
				"Video pipeline unwind failed: %d\n", stop_ret);
	}
error:
	video_device_pipeline_stop(vdev);

flush_buffers:
	video->ops->flush_buffers(video, VB2_BUF_STATE_QUEUED);

	return ret;
}

static void video_stop_streaming(struct vb2_queue *q)
{
	struct camss_video *video = vb2_get_drv_priv(q);
	struct video_device *vdev = &video->vdev;
	struct v4l2_subdev *subdevs[CAMSS_VIDEO_MAX_STREAM_SUBDEVS];
	unsigned int num, i;
	int ret;

	ret = video_collect_subdevs(vdev, subdevs, &num);
	if (ret)
		dev_err(video->camss->dev, "Video pipeline route invalid on stop: %d\n",
			ret);

	/* Keep normal stop order. A local stop failure cannot abandon the
	 * remaining devices, media pipeline or queued buffers.
	 */
	for (i = 0; i < num; i++) {
		ret = v4l2_subdev_call(subdevs[i], video, s_stream, 0);
		if (ret && ret != -ENOIOCTLCMD)
			dev_err(video->camss->dev, "Video pipeline stop failed: %d\n",
				ret);
	}

	video_device_pipeline_stop(vdev);
	video->ops->flush_buffers(video, VB2_BUF_STATE_ERROR);
}


int main(void){
 fresh(4);assert(!video_start_streaming(&q,4)&&pipeline&&steps==4);
 for(int i=0;i<4;i++)assert(seq[i]==100+i&&subs[i].active);
 video_stop_streaming(&q);assert(!pipeline&&steps==8&&flushes==1&&last_state==VB2_BUF_STATE_ERROR);
 for(int i=0;i<4;i++)assert(seq[4+i]==200+i&&!subs[i].active);tests++;
 for(int f=0;f<4;f++){
  fresh(4);start_fail=f;assert(video_start_streaming(&q,4)==-EIO&&!pipeline&&flushes==1&&last_state==VB2_BUF_STATE_QUEUED&&steps==2*f+1);
  for(int j=0;j<=f;j++)assert(seq[j]==100+j);
  for(int j=0;j<f;j++)assert(seq[f+1+j]==200+f-1-j);
  for(int j=0;j<4;j++)assert(!subs[j].active);tests++;
 }
 for(int f=1;f<4;f++)for(int sk=0;sk<f;sk++){
  fresh(4);start_fail=f;skip=sk;assert(video_start_streaming(&q,4)==-EIO&&!pipeline&&steps==2*f&&flushes==1);
  for(int j=0;j<=f;j++)assert(seq[j]==100+j);
  int p=f+1;for(int j=f-1;j>=0;j--)if(j!=sk)assert(seq[p++]==200+j);
  for(int j=0;j<4;j++)assert(!subs[j].active);tests++;
 }
 for(int f=0;f<4;f++){
  fresh(4);assert(!video_start_streaming(&q,4));stop_fail=f;
  video_stop_streaming(&q);assert(!pipeline&&steps==8&&flushes==1&&last_state==VB2_BUF_STATE_ERROR);
  for(int i=0;i<4;i++){assert(seq[4+i]==200+i);assert(subs[i].active==(i==f));}tests++;
 }
 for(int f=0;f<3;f++){
  fresh(4);start_fail=3;stop_fail=f;assert(video_start_streaming(&q,4)==-EIO&&!pipeline&&steps==7&&flushes==1);
  for(int i=0;i<3;i++)assert(seq[4+i]==202-i);
  for(int i=0;i<4;i++)assert(subs[i].active==(i==f));tests++;
 }
 fresh(4);alloc_fail=1;assert(video_start_streaming(&q,4)==-ENOMEM&&!pipeline&&!steps&&flushes==1);tests++;
 fresh(4);fmt_fail=1;assert(video_start_streaming(&q,4)==-EINVAL&&!pipeline&&!steps&&flushes==1);tests++;
 fresh(4);pads[2].remote=NULL;assert(video_start_streaming(&q,4)==-ENOLINK&&!pipeline&&!steps&&flushes==1);tests++;
 fresh(4);subs[1].entity.num_pads=0;assert(video_start_streaming(&q,4)==-ENOLINK&&!pipeline&&!steps&&flushes==1);tests++;
 fresh(4);pads[2].remote=&pads[1];assert(video_start_streaming(&q,4)==-ELOOP&&!pipeline&&!steps&&flushes==1);tests++;
 fresh(18);assert(video_start_streaming(&q,4)==-ELOOP&&!pipeline&&!steps&&flushes==1);tests++;
 fresh(4);skip=1;assert(!video_start_streaming(&q,4));video_stop_streaming(&q);assert(!pipeline&&flushes==1&&steps==8);tests++;
 assert(tests==25);printf("%d/25 cases: real start/stop/unwind function, all start/stop failures, skip, unwind failure, invalid routes, pipeline and buffer return\n",tests);
}
