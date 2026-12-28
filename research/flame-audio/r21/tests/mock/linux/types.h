#ifndef TEST_LINUX_TYPES
#define TEST_LINUX_TYPES
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
#define __packed __attribute__((packed))
#endif
