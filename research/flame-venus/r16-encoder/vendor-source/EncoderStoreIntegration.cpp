/* SPDX-License-Identifier: BSD-3-Clause */
#include "EncoderStoreIntegration.h"
#include "FlameEncoderFactory.h"
#include <v4l2_codec2/common/VideoTypes.h>
namespace android::flame_encoder {
void appendApprovedPublicEncoders(ComponentStore::Builder& builder){
 const auto names=approvedPublicEncoderNames();
 for(const auto& proof:approvedNativeProofs()){
  bool ok=false;for(const auto& name:names)if(proof.name&&name==proof.name)ok=true;
  if(!ok)continue;
  const auto codec=proof.geometry.fourcc==V4L2_PIX_FMT_H264?VideoCodec::H264:VideoCodec::HEVC;
  builder.encoder(proof.name,codec,&createEncoderFactory);
 }
}
void appendNativeQualifiedPrivateEncoders(ComponentStore::Builder& builder){
 // This function is for explicit low-priority separately named qualification
 // stores only; never call it from production/default public registration.
 const auto names=approvedNativeEncoderNames();
 for(const auto& p:approvedNativeProofs()){
  bool ok=false;for(const auto& name:names)if(p.name&&name==p.name)ok=true;
  if(!ok)continue;
  builder.encoder(p.name,p.geometry.fourcc==V4L2_PIX_FMT_H264?VideoCodec::H264:VideoCodec::HEVC,&createQualificationEncoderFactory);
 }
}
}
