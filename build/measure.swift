// Width of each text at 100pt in a font file, plus the font's vertical metrics (Core Text, on this Mac).
// Usage: measure <font-file> <text> [<text> ...]
// Prints JSON: {"name", "ascent", "descent", "cap", "widths": {text: width}}, all at 100pt.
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
for text in args.dropFirst(2) {
    let attributed = NSAttributedString(string: text, attributes: [NSAttributedString.Key(kCTFontAttributeName as String): font])
    widths[text] = CTLineGetTypographicBounds(CTLineCreateWithAttributedString(attributed), nil, nil, nil)
}
let out: [String: Any] = ["name": CTFontCopyFullName(font) as String, "ascent": CTFontGetAscent(font),
                          "descent": CTFontGetDescent(font), "cap": CTFontGetCapHeight(font), "widths": widths]
print(String(data: try! JSONSerialization.data(withJSONObject: out, options: [.sortedKeys]), encoding: .utf8)!)
