// personmask out.gray W H img...: union of Vision person masks over the images, as W x H bytes (255 = person).
import Foundation
import Vision
import AppKit
import CoreImage
let a = CommandLine.arguments
let out = a[1], W = Int(a[2])!, H = Int(a[3])!
var acc = [UInt8](repeating: 0, count: W * H)
let ctx = CIContext()
for path in a.dropFirst(4) {
    guard let img = NSImage(contentsOfFile: path) else { continue }
    var r = CGRect(origin: .zero, size: img.size)
    guard let cg = img.cgImage(forProposedRect: &r, context: nil, hints: nil) else { continue }
    let req = VNGeneratePersonSegmentationRequest()
    req.qualityLevel = .accurate
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
    guard let pb = req.results?.first?.pixelBuffer else { continue }
    var ci = CIImage(cvPixelBuffer: pb)
    ci = ci.transformed(by: CGAffineTransform(scaleX: CGFloat(W) / ci.extent.width, y: CGFloat(H) / ci.extent.height))
    var buf = [UInt8](repeating: 0, count: W * H)
    ctx.render(ci, toBitmap: &buf, rowBytes: W, bounds: CGRect(x: 0, y: 0, width: W, height: H), format: .L8, colorSpace: nil)
    for i in 0..<(W * H) where buf[i] > 127 { acc[i] = 255 }
}
FileManager.default.createFile(atPath: out, contents: Data(acc))
