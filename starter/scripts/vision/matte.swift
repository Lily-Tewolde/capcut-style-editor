// Write CapCut's cut-out mask cache for a video, for chosen source ranges, with Apple Vision person segmentation.
// Usage: matte <video> <out folder (…/matting/<id>/2)> <start-end> [<start-end> …]   (seconds of media time)
// Writes mask/<t_us> (raw 8-bit gray 256x448, upright), maskinfo/<t_us> (subject box), mocf and matting_result.json.
import AVFoundation
import CoreImage
import Foundation
import Vision

let a = CommandLine.arguments
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]))
let out = a[2]
let ranges: [(Double, Double)] = a[3...].map { let p = $0.split(separator: "-").map { Double($0)! }; return (p[0], p[1]) }
let fm = FileManager.default
try fm.createDirectory(atPath: out + "/mask", withIntermediateDirectories: true)
try fm.createDirectory(atPath: out + "/maskinfo", withIntermediateDirectories: true)
let track = asset.tracks(withMediaType: .video)[0]
let tf = track.preferredTransform
let ctx = CIContext()
let MW = 256, MH = 448
var times: [Int] = []
let request = VNGeneratePersonSegmentationRequest()
request.qualityLevel = .accurate
request.outputPixelFormat = kCVPixelFormatType_OneComponent8
for (s, e) in ranges {
    let reader = try AVAssetReader(asset: asset)
    reader.timeRange = CMTimeRange(start: CMTime(seconds: s, preferredTimescale: 600), end: CMTime(seconds: e, preferredTimescale: 600))
    let o = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
    reader.add(o)
    reader.startReading()
    while let sb = o.copyNextSampleBuffer() {
        let pts = CMSampleBufferGetPresentationTimeStamp(sb).seconds
        if pts < s - 0.001 || pts > e { continue }
        guard let pb = CMSampleBufferGetImageBuffer(sb) else { continue }
        var im = CIImage(cvPixelBuffer: pb).transformed(by: tf)          // upright, as CapCut shows it
        im = im.transformed(by: CGAffineTransform(translationX: -im.extent.minX, y: -im.extent.minY))
        let sc = 1280.0 / im.extent.height
        im = im.transformed(by: CGAffineTransform(scaleX: sc, y: sc))
        try VNImageRequestHandler(ciImage: im, options: [:]).perform([request])
        guard let mb = request.results?.first?.pixelBuffer else { continue }
        var m = CIImage(cvPixelBuffer: mb)
        m = m.transformed(by: CGAffineTransform(scaleX: CGFloat(MW) / m.extent.width, y: CGFloat(MH) / m.extent.height))
        var bytes = [UInt8](repeating: 0, count: MW * MH)
        ctx.render(m, toBitmap: &bytes, rowBytes: MW, bounds: CGRect(x: 0, y: 0, width: MW, height: MH), format: .L8, colorSpace: nil)
        // Applying preferredTransform in Core Image's y-up space turns the picture 180 degrees, so turn the mask back.
        // (Flipping rows only left every mask mirrored left to right: checked against CapCut's own masks, 2026-12-16.)
        let flipped = [UInt8](bytes.reversed())
        let k = Int((pts * 30).rounded())
        let t = Int((Double(k) * 1_000_000 / 30).rounded())
        if times.last == t { continue }
        var x0 = MW, x1 = -1, y0 = MH, y1 = -1
        for y in 0..<MH { for x in 0..<MW where flipped[y * MW + x] > 127 { x0 = min(x0, x); x1 = max(x1, x); y0 = min(y0, y); y1 = max(y1, y) } }
        try Data(flipped).write(to: URL(fileURLWithPath: "\(out)/mask/\(t)"))
        let box = x1 < 0 ? (0.0, 0.0, 0.0, 0.0) : (Double(x0) / Double(MW), Double(y0) / Double(MH), Double(x1 + 1) / Double(MW), Double(y1 + 1) / Double(MH))
        let info = "{\n\t\"boundingBox\":\t{\n\t\t\"left\":\t\(box.0),\n\t\t\"top\":\t\(box.1),\n\t\t\"right\":\t\(box.2),\n\t\t\"bottom\":\t\(box.3),\n\t\t\"width\":\t\(MW),\n\t\t\"height\":\t\(MH)\n\t}\n}"
        try info.write(toFile: "\(out)/maskinfo/\(t)", atomically: true, encoding: .utf8)
        times.append(t)
    }
}
times.sort()
let mocf = "{\n\t\"desc\":\t{\n\t\t\"num\":\t\(times.count)\n\t},\n\t\"data\":\t\"" + times.map(String.init).joined(separator: ",") + ",\"\n}"
try mocf.write(toFile: out + "/mocf", atomically: true, encoding: .utf8)
let rr = ranges.map { "{\"end\":\(Int(($0.1 * 1000).rounded()) * 1000),\"start\":\(Int(($0.0 * 1000).rounded()) * 1000)}" }.joined(separator: ",")
try "{\"result_time_range\":[\(rr)]}".write(toFile: out + "/matting_result.json", atomically: true, encoding: .utf8)
print("\(times.count) masks in \(ranges.count) ranges")
