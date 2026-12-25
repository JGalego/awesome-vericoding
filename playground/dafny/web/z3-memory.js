// The official Z3 build asks for exactly 1 GiB of memory, which many phones
// refuse. build.mjs lowers the minimum declared in the binary to MINIMUM; the
// page then asks for as much as the device will give.
const PAGE = 65536;
export const MINIMUM = 256 * 1024 * 1024;

export function allocate(sizesInMiB) {
  for (const size of sizesInMiB) {
    const pages = (size * 1024 * 1024) / PAGE;
    try {
      return new WebAssembly.Memory({ initial: pages, maximum: pages, shared: true });
    } catch {
      // Too big for this device: try the next size down.
    }
  }
  throw new Error("This device does not have enough memory to run Z3.");
}
