// Find the face and the person outline in each image, on this Mac (Apple Vision, no network).
// Usage: swift headpos.swift <image> [<image> ...]
// Prints one JSON line per image: face boxes and a 54x96 person mask, top-left origin, normalized.
import Foundation
import Vision
import CoreImage
import AppKit

func cgImage(_ path: String) -> CGImage? {
    guard let img = NSImage(contentsOfFile: path) else { return nil }
    var rect = CGRect(origin: .zero, size: img.size)
    return img.cgImage(forProposedRect: &rect, context: nil, hints: nil)
}

for path in CommandLine.arguments.dropFirst() {
    guard let cg = cgImage(path) else { print("{\"image\":\"\(path)\",\"error\":\"unreadable\"}"); continue }
    let handler = VNImageRequestHandler(cgImage: cg, options: [:])
    let faces = VNDetectFaceRectanglesRequest()
    let person = VNGeneratePersonSegmentationRequest()
    person.qualityLevel = .accurate
    person.outputPixelFormat = kCVPixelFormatType_OneComponent8
    try? handler.perform([faces, person])
    var faceList: [[Double]] = []
    for f in faces.results ?? [] {
        let b = f.boundingBox  // bottom-left origin
        faceList.append([b.minX, 1 - b.maxY, b.width, b.height])
    }
    var maskRows: [String] = []
    if let pb = person.results?.first?.pixelBuffer {
        CVPixelBufferLockBaseAddress(pb, .readOnly)
        let w = CVPixelBufferGetWidth(pb), h = CVPixelBufferGetHeight(pb)
        let stride = CVPixelBufferGetBytesPerRow(pb)
        let base = CVPixelBufferGetBaseAddress(pb)!.assumingMemoryBound(to: UInt8.self)
        let gw = 54, gh = 96
        for gy in 0..<gh {
            var row = ""
            for gx in 0..<gw {
                let x = min(w - 1, Int((Double(gx) + 0.5) / Double(gw) * Double(w)))
                let y = min(h - 1, Int((Double(gy) + 0.5) / Double(gh) * Double(h)))
                row += base[y * stride + x] > 127 ? "1" : "0"
            }
            maskRows.append(row)
        }
        CVPixelBufferUnlockBaseAddress(pb, .readOnly)
    }
    let obj: [String: Any] = ["image": path, "faces": faceList, "mask": maskRows]
    let data = try! JSONSerialization.data(withJSONObject: obj)
    print(String(data: data, encoding: .utf8)!)
}
