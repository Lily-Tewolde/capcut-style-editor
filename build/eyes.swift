// How open the creator's eyes are, frame by frame, over a stretch of a video (Apple Vision, on this Mac).
// Usage: eyes <video> <start-seconds> <end-seconds> [fps]   (fps defaults to 10)
// One line per frame: time openLeft openRight pupilLeft pupilRight faceX faceY faceW faceH, or "time none".
// open = eye height / eye width, which drops while the lids are lowered (looking down, or a blink).
// pupil = where the pupil sits inside the eye, 0 at the lower lid and 1 at the upper.
// face = the face box as fractions of the frame, measured from the top-left corner.
import AVFoundation
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count >= 4, let start = Double(args[2]), let end = Double(args[3]) else {
    FileHandle.standardError.write("usage: eyes <video> <start-seconds> <end-seconds> [fps]\n".data(using: .utf8)!)
    exit(2)
}
let fps = args.count > 4 ? Double(args[4]) ?? 10 : 10

let generator = AVAssetImageGenerator(asset: AVURLAsset(url: URL(fileURLWithPath: args[1])))
generator.appliesPreferredTrackTransform = true
generator.requestedTimeToleranceBefore = .zero
generator.requestedTimeToleranceAfter = .zero
generator.maximumSize = CGSize(width: 1920, height: 1920)

func span(_ points: [CGPoint]) -> (CGFloat, CGFloat, CGFloat, CGFloat) {
    let xs = points.map(\.x), ys = points.map(\.y)
    return (xs.min()!, xs.max()!, ys.min()!, ys.max()!)
}

var k = 0
while true {
    let t = start + Double(k) / fps
    if t >= end - 1e-6 { break }
    k += 1
    let stamp = String(format: "%.3f", t)
    guard let frame = try? generator.copyCGImage(at: CMTime(seconds: t, preferredTimescale: 6000), actualTime: nil) else {
        print("\(stamp) none"); continue
    }
    let request = VNDetectFaceLandmarksRequest()
    try? VNImageRequestHandler(cgImage: frame, options: [:]).perform([request])
    guard let face = (request.results ?? []).max(by: { $0.boundingBox.width < $1.boundingBox.width }),
          let marks = face.landmarks, let le = marks.leftEye, let re = marks.rightEye,
          let lp = marks.leftPupil, let rp = marks.rightPupil else {
        print("\(stamp) none"); continue
    }
    var open: [String] = [], pupil: [String] = []
    for (eye, p) in [(le, lp), (re, rp)] {
        let (x0, x1, y0, y1) = span(eye.normalizedPoints)
        open.append(String(format: "%.3f", (y1 - y0) / max(x1 - x0, 0.0001)))
        pupil.append(String(format: "%.3f", (p.normalizedPoints[0].y - y0) / max(y1 - y0, 0.0001)))
    }
    let b = face.boundingBox
    let box = String(format: "%.3f %.3f %.3f %.3f", b.minX, 1 - b.maxY, b.width, b.height)
    print("\(stamp) \(open.joined(separator: " ")) \(pupil.joined(separator: " ")) \(box)")
}
