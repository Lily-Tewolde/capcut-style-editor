// Draw placed text and images over a real frame, with the person cut out on top, the way a CapCut
// draft with a cut-out layer shows them (AVFoundation, Core Text and Apple Vision, on this Mac).
// Usage: preview <jobs.json>
// jobs.json: [{"video", "time", "out", "font", "cutout": true,
//              "texts": [{"text", "x", "y", "size"}], "images": [{"path", "x", "y", "scale"}]}]
// x and y are CapCut positions (-1 to 1, y up); size is font size x scale; scale is CapCut's photo scale.
import AVFoundation
import AppKit
import CoreImage
import CoreText
import Foundation
import Vision

struct Text: Decodable { let text: String; let x: Double; let y: Double; let size: Double }
struct Picture: Decodable { let path: String; let x: Double; let y: Double; let scale: Double }
struct Job: Decodable {
    let video: String; let time: Double; let out: String; let font: String
    let cutout: Bool?; let texts: [Text]?; let images: [Picture]?
}
let K = 0.00579  // CapCut: text at font size S and scale 1 is (width at 100pt) x S/100 x K frame widths wide

let jobs = try! JSONDecoder().decode([Job].self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1])))
let context = CIContext()
var fonts: [String: CTFontDescriptor] = [:]

func image(_ path: String) -> CGImage? {
    guard let ns = NSImage(contentsOfFile: path) else { return nil }
    var rect = CGRect(origin: .zero, size: ns.size)
    return ns.cgImage(forProposedRect: &rect, context: nil, hints: nil)
}

for job in jobs {
    let generator = AVAssetImageGenerator(asset: AVURLAsset(url: URL(fileURLWithPath: job.video)))
    generator.appliesPreferredTrackTransform = true
    generator.requestedTimeToleranceBefore = .zero
    generator.requestedTimeToleranceAfter = .zero
    generator.maximumSize = CGSize(width: 960, height: 960)
    guard let frame = try? generator.copyCGImage(at: CMTime(seconds: job.time, preferredTimescale: 6000), actualTime: nil) else { continue }
    let W = frame.width, H = frame.height
    let c = CGContext(data: nil, width: W, height: H, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.draw(frame, in: CGRect(x: 0, y: 0, width: W, height: H))
    for pic in job.images ?? [] {
        guard let im = image(pic.path) else { continue }
        let fit = min(Double(W) / Double(im.width), Double(H) / Double(im.height))  // CapCut fits a photo inside the frame
        let w = Double(im.width) * fit * pic.scale, h = Double(im.height) * fit * pic.scale
        let cx = (pic.x + 1) / 2 * Double(W), cy = (pic.y + 1) / 2 * Double(H)
        c.draw(im, in: CGRect(x: cx - w / 2, y: cy - h / 2, width: w, height: h))
    }
    if fonts[job.font] == nil {
        fonts[job.font] = (CTFontManagerCreateFontDescriptorsFromURL(URL(fileURLWithPath: job.font) as CFURL) as? [CTFontDescriptor])?.first
    }
    if let descriptor = fonts[job.font] {
        for t in job.texts ?? [] {
            let points = t.size * K * Double(W)
            let font = CTFontCreateWithFontDescriptor(descriptor, CGFloat(points), nil)
            let attributed = NSAttributedString(string: t.text, attributes: [
                NSAttributedString.Key(kCTFontAttributeName as String): font,
                NSAttributedString.Key(kCTForegroundColorAttributeName as String): CGColor(red: 1, green: 1, blue: 1, alpha: 1)])
            let line = CTLineCreateWithAttributedString(attributed)
            let width = CTLineGetTypographicBounds(line, nil, nil, nil)
            let ascent = Double(CTFontGetAscent(font)), descent = Double(CTFontGetDescent(font))
            let cx = (t.x + 1) / 2 * Double(W), cy = (t.y + 1) / 2 * Double(H)  // CapCut centres the line box
            c.textPosition = CGPoint(x: cx - width / 2, y: cy - (ascent - descent) / 2)
            CTLineDraw(line, c)
        }
    }
    if job.cutout ?? true {
        let request = VNGeneratePersonSegmentationRequest()
        request.qualityLevel = .accurate
        try? VNImageRequestHandler(cgImage: frame, options: [:]).perform([request])
        if let buffer = request.results?.first?.pixelBuffer {
            var mask = CIImage(cvPixelBuffer: buffer)
            mask = mask.transformed(by: CGAffineTransform(scaleX: CGFloat(W) / mask.extent.width, y: CGFloat(H) / mask.extent.height))
            let rect = CGRect(x: 0, y: 0, width: W, height: H)
            let person = CIImage(cgImage: frame).applyingFilter("CIBlendWithMask", parameters: [
                kCIInputBackgroundImageKey: CIImage(color: .clear).cropped(to: rect), kCIInputMaskImageKey: mask])
            if let cut = context.createCGImage(person, from: rect) { c.draw(cut, in: rect) }
        }
    }
    let png = NSBitmapImageRep(cgImage: c.makeImage()!).representation(using: .png, properties: [:])!
    try! png.write(to: URL(fileURLWithPath: job.out))
}
