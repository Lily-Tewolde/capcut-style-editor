// Draw placed text and images over a real frame, with the person cut out on top, the way a CapCut
// draft with a cut-out layer shows them (AVFoundation, Core Text and Apple Vision, on this Mac).
// Usage: preview <jobs.json>
// jobs.json: [{"video", "time", "out", "font", "cutout": true, "shift": 0,
//              "texts": [{"text", "x", "y", "size", "font"?}], "images": [{"path", "x", "y", "scale", "mask"?, "rotation"?}]}]
// x and y are CapCut positions (-1 to 1, y up); size is font size x scale; scale is CapCut's photo scale.
// mask: a CapCut matting folder (<id>/<n>/mask/0 plus maskinfo/0) to cut the image out the way CapCut does.
// shift: move the video frame down by this share of the frame height, to stand in for a clip framed lower.
import AVFoundation
import AppKit
import CoreImage
import CoreText
import Foundation
import Vision

struct Text: Decodable { let text: String; let x: Double; let y: Double; let size: Double; let font: String? }
struct Picture: Decodable { let path: String; let x: Double; let y: Double; let scale: Double; let mask: String?; let rotation: Double? }
struct Job: Decodable {
    let video: String; let time: Double; let out: String; let font: String
    let cutout: Bool?; let shift: Double?; let texts: [Text]?; let images: [Picture]?; let bg: String?
}
let K = 0.00579  // CapCut: text at font size S and scale 1 is (width at 100pt) x S/100 x K frame widths wide

let jobs = try! JSONDecoder().decode([Job].self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1])))
let context = CIContext()
var fonts: [String: CTFontDescriptor] = [:]

/// A CapCut matting folder holds the mask as raw 8-bit gray, stretched over the whole image.
func masked(_ im: CGImage, folder: String) -> CGImage {
    let fm = FileManager.default
    guard let sub = (try? fm.contentsOfDirectory(atPath: folder))?.first(where: { Int($0) != nil }) else { return im }
    let base = (folder as NSString).appendingPathComponent(sub)
    guard let info = try? JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: base + "/maskinfo/0"))) as? [String: Any],
          let box = info["boundingBox"] as? [String: Any], let w = box["width"] as? Int, let h = box["height"] as? Int,
          let raw = try? Data(contentsOf: URL(fileURLWithPath: base + "/mask/0")), raw.count == w * h,
          let provider = CGDataProvider(data: raw as CFData),
          let mask = CGImage(width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 8, bytesPerRow: w, space: CGColorSpaceCreateDeviceGray(),
                             bitmapInfo: CGBitmapInfo(rawValue: 0), provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    else { return im }
    let c = CGContext(data: nil, width: im.width, height: im.height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let rect = CGRect(x: 0, y: 0, width: im.width, height: im.height)
    c.clip(to: rect, mask: mask)
    c.draw(im, in: rect)
    return c.makeImage() ?? im
}

func image(_ path: String) -> CGImage? {
    guard let ns = NSImage(contentsOfFile: path) else { return nil }
    var rect = CGRect(origin: .zero, size: ns.size)
    return ns.cgImage(forProposedRect: &rect, context: nil, hints: nil)
}

for job in jobs {
    var still: CGImage? = nil
    if job.video.hasSuffix(".png") { still = image(job.video) } else {
        let generator = AVAssetImageGenerator(asset: AVURLAsset(url: URL(fileURLWithPath: job.video)))
        generator.appliesPreferredTrackTransform = true
        generator.requestedTimeToleranceBefore = .zero
        generator.requestedTimeToleranceAfter = .zero
        generator.maximumSize = CGSize(width: 960, height: 960)
        still = try? generator.copyCGImage(at: CMTime(seconds: job.time, preferredTimescale: 6000), actualTime: nil)
    }
    guard let frame = still else { continue }
    let W = frame.width, H = frame.height
    let c = CGContext(data: nil, width: W, height: H, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let drop = (job.shift ?? 0) * Double(H)
    let frameRect = CGRect(x: 0, y: -drop, width: Double(W), height: Double(H))
    c.setFillColor(CGColor(gray: 0.5, alpha: 1))
    c.fill(CGRect(x: 0, y: 0, width: W, height: H))
    if let b = job.bg.flatMap(image) { c.draw(b, in: CGRect(x: 0, y: 0, width: W, height: H)) } else { c.draw(frame, in: frameRect) }
    for pic in job.images ?? [] {
        guard let original = image(pic.path) else { continue }
        let im = pic.mask.map { masked(original, folder: $0) } ?? original
        let fit = min(Double(W) / Double(im.width), Double(H) / Double(im.height))  // CapCut fits a photo inside the frame
        let w = Double(im.width) * fit * pic.scale, h = Double(im.height) * fit * pic.scale
        let cx = (pic.x + 1) / 2 * Double(W), cy = (pic.y + 1) / 2 * Double(H)
        c.saveGState()
        c.translateBy(x: cx, y: cy)
        c.rotate(by: -CGFloat((pic.rotation ?? 0) * .pi / 180))  // CapCut turns positive angles clockwise
        c.draw(im, in: CGRect(x: -w / 2, y: -h / 2, width: w, height: h))
        c.restoreGState()
    }
    for t in job.texts ?? [] {
        let path = t.font ?? job.font
        if fonts[path] == nil {
            fonts[path] = (CTFontManagerCreateFontDescriptorsFromURL(URL(fileURLWithPath: path) as CFURL) as? [CTFontDescriptor])?.first
        }
        if let descriptor = fonts[path] {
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
            if let cut = context.createCGImage(person, from: rect) { c.draw(cut, in: frameRect) }
        }
    }
    let png = NSBitmapImageRep(cgImage: c.makeImage()!).representation(using: .png, properties: [:])!
    try! png.write(to: URL(fileURLWithPath: job.out))
}
