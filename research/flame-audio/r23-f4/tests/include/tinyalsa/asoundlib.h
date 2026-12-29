#ifndef TINYALSA_STUB
#define TINYALSA_STUB
struct pcm { int fd; unsigned int buffer; };
static inline int pcm_get_poll_fd(struct pcm*p){return p->fd;}
static inline unsigned int pcm_get_buffer_size(struct pcm*p){return p->buffer;}
#endif
