// What the background looks like while something is on screen (AVFoundation and Apple Vision, on this Mac).
// Usage: wallmap <video> <width> <height> <out-dir> <seconds> [<seconds> ...]
// Writes two width x height byte maps, rows from the top of the frame:
//   bright.gray  the brightest each spot gets over those moments (luma, 0-255)
//   person.gray  255 wherever the person is in any of those moments, else 0
import AVFoundation
import CoreImage
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count >= 6, let W = Int(args[2]), let H = Int(args[3]) else {
    FileHandle.standardError.write("usage: wallmap <video> <width> <height> <out-dir> <seconds>...\n".data(using: .utf8)!)
    exit(2)
}
let generator = AVAssetImageGenerator(asset: AVURLAsset(url: URL(fileURLWithPath: args[1])))
generator.appliesPreferredTrackTransform = true
generator.requestedTimeToleranceBefore = .zero
generator.requestedTimeToleranceAfter = .zero
generator.maximumSize = CGSize(width: 1080, height: 1080)
let context = CIContext()
var bright = [UInt8](repeating: 0, count: W * H)
var person = [UInt8](repeating: 0, count: W * H)

func render(_ image: CIImage, format: CIFormat, bytesPerPixel: Int) -> [UInt8] {
    let scaled = image.transformed(by: CGAffineTransform(scaleX: CGFloat(W) / image.extent.width, y: CGFloat(H) / image.extent.height))
    var buffer = [UInt8](repeating: 0, count: W * H * bytesPerPixel)
    context.render(scaled, toBitmap: &buffer, rowBytes: W * bytesPerPixel, bounds: CGRect(x: 0, y: 0, width: W, height: H),
                   format: format, colorSpace: format == .L8 ? nil : CGColorSpaceCreateDeviceRGB())
    return buffer
}

for value in args.dropFirst(5) {
    guard let seconds = Double(value),
          let frame = try? generator.copyCGImage(at: CMTime(seconds: seconds, preferredTimescale: 6000), actualTime: nil) else { continue }
    let rgba = render(CIImage(cgImage: frame), format: .RGBA8, bytesPerPixel: 4)
    for i in 0..<(W * H) {
        let luma = 0.299 * Double(rgba[4 * i]) + 0.587 * Double(rgba[4 * i + 1]) + 0.114 * Double(rgba[4 * i + 2])
        bright[i] = max(bright[i], UInt8(min(255, luma.rounded())))
    }
    let request = VNGeneratePersonSegmentationRequest()
    request.qualityLevel = .accurate
    try? VNImageRequestHandler(cgImage: frame, options: [:]).perform([request])
    if let mask = request.results?.first?.pixelBuffer {
        let m = render(CIImage(cvPixelBuffer: mask), format: .L8, bytesPerPixel: 1)
        for i in 0..<(W * H) where m[i] > 127 { person[i] = 255 }
    }
}
let dir = URL(fileURLWithPath: args[4])
try! Data(bright).write(to: dir.appendingPathComponent("bright.gray"))
try! Data(person).write(to: dir.appendingPathComponent("person.gray"))
