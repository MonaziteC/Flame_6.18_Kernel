#include <openssl/sha.h>
#include <stddef.h>
#define SHA256_DIGEST_SIZE SHA256_DIGEST_LENGTH
static inline void sha256(const void *data,size_t size,unsigned char *out){
	SHA256(data,size,out);
}
