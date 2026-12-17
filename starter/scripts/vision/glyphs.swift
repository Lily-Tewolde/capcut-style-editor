// glyphs <font-file> <text>...: JSON {text: {"width", "glyphs": [[x0, x1, y0, y1], ...]}} at 100pt, baseline at y 0.
import CoreText
import Foundation
let a = CommandLine.arguments
let desc = (CTFontManagerCreateFontDescriptorsFromURL(URL(fileURLWithPath: a[1]) as CFURL) as! [CTFontDescriptor])[0]
let font = CTFontCreateWithFontDescriptor(desc, 100, nil)
var out: [String: Any] = ["ascent": CTFontGetAscent(font), "descent": CTFontGetDescent(font)]
var words: [String: Any] = [:]
for text in a.dropFirst(2) {
    let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: [NSAttributedString.Key(kCTFontAttributeName as String): font]))
    var rects: [[Double]] = []
    for run in CTLineGetGlyphRuns(line) as! [CTRun] {
        let n = CTRunGetGlyphCount(run)
        var glyphs = [CGGlyph](repeating: 0, count: n), pos = [CGPoint](repeating: .zero, count: n)
        CTRunGetGlyphs(run, CFRange(location: 0, length: n), &glyphs)
        CTRunGetPositions(run, CFRange(location: 0, length: n), &pos)
        var boxes = [CGRect](repeating: .zero, count: n)
        CTFontGetBoundingRectsForGlyphs(font, .horizontal, glyphs, &boxes, n)
        for i in 0..<n where boxes[i].width > 0 {
            let r = boxes[i].offsetBy(dx: pos[i].x, dy: pos[i].y)
            rects.append([Double(r.minX), Double(r.maxX), Double(r.minY), Double(r.maxY)])
        }
    }
    words[text] = ["width": CTLineGetTypographicBounds(line, nil, nil, nil), "glyphs": rects]
}
out["words"] = words
print(String(data: try! JSONSerialization.data(withJSONObject: out), encoding: .utf8)!)
