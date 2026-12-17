// Eye openness and pupil height per image (Apple Vision face landmarks, on this Mac).
// Usage: swift gaze.swift <image> [...]; prints: name openL openR pupilL pupilR pitch
// open = eye height / eye width; pupil = pupil height inside the eye, 0 at the bottom lid, 1 at the top.
import Foundation
import Vision
import AppKit

func span(_ pts: [CGPoint]) -> (CGFloat, CGFloat, CGFloat, CGFloat) {
    let xs = pts.map(\.x), ys = pts.map(\.y)
    return (xs.min()!, xs.max()!, ys.min()!, ys.max()!)
}

for path in CommandLine.arguments.dropFirst() {
    let name = (path as NSString).lastPathComponent
    guard let img = NSImage(contentsOfFile: path) else { continue }
    var rect = CGRect(origin: .zero, size: img.size)
    guard let cg = img.cgImage(forProposedRect: &rect, context: nil, hints: nil) else { continue }
    let req = VNDetectFaceLandmarksRequest()
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
    guard let f = (req.results ?? []).max(by: { $0.boundingBox.width < $1.boundingBox.width }),
          let lm = f.landmarks, let le = lm.leftEye, let re = lm.rightEye,
          let lp = lm.leftPupil, let rp = lm.rightPupil else { print("\(name) none"); continue }
    var out: [String] = []
    var pup: [String] = []
    for (eye, pupil) in [(le, lp), (re, rp)] {
        let (x0, x1, y0, y1) = span(eye.normalizedPoints)
        out.append(String(format: "%.3f", (y1 - y0) / max(x1 - x0, 0.0001)))
        let p = pupil.normalizedPoints[0]
        pup.append(String(format: "%.3f", (p.y - y0) / max(y1 - y0, 0.0001)))
    }
    let pitch = f.pitch.map { String(format: "%.1f", $0.doubleValue * 180 / .pi) } ?? "nan"
    print("\(name) \(out.joined(separator: " ")) \(pup.joined(separator: " ")) \(pitch)")
}
