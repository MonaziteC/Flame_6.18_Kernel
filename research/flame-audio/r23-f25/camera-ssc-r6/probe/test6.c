// SPDX-License-Identifier: Apache-2.0; synthetic fixtures exercise decoder only, never reported as hardware.
#include <assert.h>
#include <stdio.h>
#include "capture6.h"
static struct sq_slice buf(struct sq_buf*b){return(struct sq_slice){b->b,b->n};}
int main(void){
 struct sq_buf f={0};struct lane l={.stage=SAMPLE};uint32_t bits=0x40400000u;
 sq_f32(&f,1,bits);sq_var(&f,2,3);assert(dataevent(2,1025,11,buf(&f),&l)==-1);sq_f32(&f,1,bits);sq_f32(&f,1,bits);assert(dataevent(2,1025,11,buf(&f),&l)==1&&l.count==1);assert(dataevent(2,1025,11,buf(&f),&l)==-1);
 assert(dataevent(0,768,19,buf(&f),&l)==0);sq_f32(&f,1,0x7f800000);assert(dataevent(0,1025,18,buf(&f),&l)==-1);
 f=(struct sq_buf){0};sq_f32(&f,1,bits);sq_f32(&f,1,0x40000000u);sq_var(&f,2,2);assert(dataevent(3,1025,19,buf(&f),&l)==1);
 f=(struct sq_buf){0};sq_var(&f,1,0);sq_var(&f,2,400);sq_var(&f,3,3);assert(dataevent(4,1025,20,buf(&f),&l)==0);assert(dataevent(4,769,20,buf(&f),&l)==1);sq_var(&f,1,1);assert(dataevent(4,769,21,buf(&f),&l)==-1);
 f=(struct sq_buf){0};sq_f32(&f,1,0xc47a0000);sq_var(&f,2,3);assert(dataevent(5,1025,21,buf(&f),&l)==-1);
 struct lane a={.mode=-1,.avail=-1};struct sq_buf one={0},group={0},att={0},all={0};
 sq_f64(&one,4,1);sq_nested(&group,1,&one);sq_var(&att,1,16);sq_nested(&att,2,&group);sq_nested(&all,1,&att);
 assert(attrs(buf(&all),&a)==0&&a.mode==1&&a.avail==-1);one=group=att=(struct sq_buf){0};sq_var(&one,5,1);sq_nested(&group,1,&one);sq_var(&att,1,3);sq_nested(&att,2,&group);sq_nested(&all,1,&att);
 assert(attrs(buf(&all),&a)==1&&a.avail==1);
 a.stage=SAMPLE;a.uid=(struct sq_uid){7,1};assert(!make_req(3,&a,0).bad);a.mode=0;assert(make_req(3,&a,0).bad);a.rate=13;assert(!make_req(3,&a,0).bad);a.rate=26;assert(make_req(3,&a,0).bad);
 struct sq_buf suid={0};sq_bytes(&suid,1,"gyro",4);assert(idof(buf(&suid),"accel",&a)<0);assert(!idof(buf(&suid),"gyro",&a)&&!(a.uid.lo|a.uid.hi));
 unsigned char noack[]={2,1,0,0x20,0,0,0};
 assert(feed(0,&a,noack,sizeof noack)==-1);
 unsigned char ack[25]={2,1,0,0x20,0,18,0,2,4,0,0,0,0,0,16,8,0,0x31,0,0,0,0,0,0,0};
 assert(feed(0,&a,ack,sizeof ack)==0&&a.ack&&a.cid==0x31);assert(feed(0,&a,ack,sizeof ack)<0);
 a=(struct lane){.cidset=1,.cid=0x32};assert(feed(0,&a,ack,sizeof ack)<0);
 puts("QMI six-stream decoder fixture passed (no hardware data).");
}
