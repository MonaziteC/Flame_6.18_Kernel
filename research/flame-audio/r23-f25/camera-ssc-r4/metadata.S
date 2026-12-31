// For the exact F25 IMX363 HAL only. Internal crop coordinates remain native.
// Return Android active rectangle relative to the effective 4032x3024 array.
.text
ldr x8,[x8,#8]
stp xzr,x8,[x20]
// DT mounting angle 90, Android preview needs 90 rather than 360-90.
// Retain the original modulo and downstream metadata/config checks.
mov w9,w0
