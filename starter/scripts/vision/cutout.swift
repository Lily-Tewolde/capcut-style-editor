// Cut the subject out of a picture with Apple Vision and save it as a trimmed PNG with transparency.
// Usage: cutout <in> <out.png> [keepalpha]   (keepalpha: the picture already has a see-through background)
import AppKit
import CoreImage
import Vision

let args = CommandLine.arguments
let url = URL(fileURLWithPath: args[1])
guard let src = CGImageSourceCreateWithURL(url as CFURL, nil), let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { fatalError("can't read") }
let W = img.width, H = img.height
let ctx = CIContext()
var out: CIImage
if args.count > 3 && args[3] == "keepalpha" {
    out = CIImage(cgImage: img)
} else {
    let req = VNGenerateForegroundInstanceMaskRequest()
    try VNImageRequestHandler(cgImage: img).perform([req])
    guard let obs = req.results?.first else { fatalError("no subject found") }
    let buf = try obs.generateMaskedImage(ofInstances: obs.allInstances, from: VNImageRequestHandler(cgImage: img), croppedToInstancesExtent: false)
    out = CIImage(cvPixelBuffer: buf)
}
guard let cg = ctx.createCGImage(out, from: out.extent) else { fatalError("render") }
// trim to the visible pixels, with a small margin
let c = CGContext(data: nil, width: W, height: H, bitsPerComponent: 8, bytesPerRow: W * 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
c.draw(cg, in: CGRect(x: 0, y: 0, width: W, height: H))
let p = c.data!.bindMemory(to: UInt8.self, capacity: W * H * 4)
var x0 = W, x1 = -1, y0 = H, y1 = -1
for y in 0..<H { for x in 0..<W where p[(y * W + x) * 4 + 3] > 24 { x0 = min(x0, x); x1 = max(x1, x); y0 = min(y0, y); y1 = max(y1, y) } }
let m = max(4, Int(Double(max(x1 - x0, y1 - y0)) * 0.02))
let r = CGRect(x: max(0, x0 - m), y: max(0, y0 - m), width: min(W, x1 + m + 1) - max(0, x0 - m), height: min(H, y1 + m + 1) - max(0, y0 - m))
let full = c.makeImage()!
// CGContext memory is bottom-up for drawing but makeImage is top-down; rows in p are top-down here
let cropped = full.cropping(to: r)!
let rep = NSBitmapImageRep(cgImage: cropped)
try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: args[2]))
print("\(args[2].split(separator: "/").last!) \(cropped.width)x\(cropped.height)")
