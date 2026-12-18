// Width and letter shapes of each text at 100pt in a font file, plus the font's vertical metrics (Core Text, on this Mac).
// Usage: measure <font-file> <text> [<text> ...]
// Prints JSON: {"name", "ascent", "descent", "cap", "widths": {text: width}, "glyphs": {text: [[x0, x1, y0, y1], ...]}},
// all at 100pt. Each glyph box is where one letter's ink sits, measured from the start of the line, baseline at y 0, y up.
import CoreText
import Foundation

let args = CommandLine.arguments
guard args.count >= 3 else {
    FileHandle.standardError.write("usage: measure <font-file> <text> [<text> ...]\n".data(using: .utf8)!)
    exit(2)
}
let url = URL(fileURLWithPath: args[1]) as CFURL
guard let descriptors = CTFontManagerCreateFontDescriptorsFromURL(url) as? [CTFontDescriptor], let first = descriptors.first else {
    FileHandle.standardError.write("no font in \(args[1])\n".data(using: .utf8)!)
    exit(1)
}
let font = CTFontCreateWithFontDescriptor(first, 100, nil)
var widths: [String: Double] = [:]
var glyphs: [String: [[Double]]] = [:]
for text in args.dropFirst(2) {
    let attributed = NSAttributedString(string: text, attributes: [NSAttributedString.Key(kCTFontAttributeName as String): font])
    let line = CTLineCreateWithAttributedString(attributed)
    widths[text] = CTLineGetTypographicBounds(line, nil, nil, nil)
    var boxes: [[Double]] = []
    for run in CTLineGetGlyphRuns(line) as! [CTRun] {
        var runFont = font  // a letter the font lacks comes from a fallback font, with its own shapes
        if let value = (CTRunGetAttributes(run) as NSDictionary)[kCTFontAttributeName as String] { runFont = value as! CTFont }
        let n = CTRunGetGlyphCount(run)
        var ids = [CGGlyph](repeating: 0, count: n), positions = [CGPoint](repeating: .zero, count: n)
        var rects = [CGRect](repeating: .zero, count: n)
        CTRunGetGlyphs(run, CFRange(location: 0, length: n), &ids)
        CTRunGetPositions(run, CFRange(location: 0, length: n), &positions)
        CTFontGetBoundingRectsForGlyphs(runFont, .horizontal, ids, &rects, n)
        for i in 0..<n where rects[i].width > 0 && rects[i].height > 0 {  // spaces have no ink
            let r = rects[i].offsetBy(dx: positions[i].x, dy: positions[i].y)
            boxes.append([Double(r.minX), Double(r.maxX), Double(r.minY), Double(r.maxY)])
        }
    }
    glyphs[text] = boxes
}
let out: [String: Any] = ["name": CTFontCopyFullName(font) as String, "ascent": CTFontGetAscent(font),
                          "descent": CTFontGetDescent(font), "cap": CTFontGetCapHeight(font), "widths": widths, "glyphs": glyphs]
print(String(data: try! JSONSerialization.data(withJSONObject: out, options: [.sortedKeys]), encoding: .utf8)!)
