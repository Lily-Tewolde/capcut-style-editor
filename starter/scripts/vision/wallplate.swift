// Clean plate of a still camera's background wall: the wall as it looks without passing light or the person,
// built from many frames (AVFoundation, Apple Vision, on this Mac).
// Usage: wallplate <video> <out.png> <scan-from> <t1> <t2> ...
//   scan-from: share of the frame height (from the top) where the search for the bottom of the wall starts.
// Writes an RGBA PNG at twice the working size: opaque over the wall, transparent below it (the bed, the person's lap),
// with a soft edge. Put it above the footage and below a cut-out of the person.
import AVFoundation
import AppKit
import CoreImage
import Foundation
import Vision

let args = CommandLine.arguments
let video = args[1], outPath = args[2], scanFrom = Double(args[3])!
let times = args.dropFirst(4).compactMap(Double.init)
let W = 1080, H = 1920, N = W * H

let gen = AVAssetImageGenerator(asset: AVURLAsset(url: URL(fileURLWithPath: video)))
gen.appliesPreferredTrackTransform = true
gen.requestedTimeToleranceBefore = .zero
gen.requestedTimeToleranceAfter = .zero
gen.maximumSize = CGSize(width: 1920, height: 1920)
let ci = CIContext()

func rgba(_ cg: CGImage) -> [UInt8] {
    var buf = [UInt8](repeating: 0, count: N * 4)
    let c = CGContext(data: &buf, width: W, height: H, bitsPerComponent: 8, bytesPerRow: W * 4, space: CGColorSpaceCreateDeviceRGB(),
                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.draw(cg, in: CGRect(x: 0, y: 0, width: W, height: H))
    return buf  // rows from the top
}

func personMask(_ cg: CGImage) -> [Bool] {
    let req = VNGeneratePersonSegmentationRequest()
    req.qualityLevel = .accurate
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
    var m = [Bool](repeating: false, count: N)
    guard let pb = req.results?.first?.pixelBuffer else { return m }
    var im = CIImage(cvPixelBuffer: pb)
    im = im.transformed(by: CGAffineTransform(scaleX: CGFloat(W) / im.extent.width, y: CGFloat(H) / im.extent.height))
    var g = [UInt8](repeating: 0, count: N)
    ci.render(im, toBitmap: &g, rowBytes: W, bounds: CGRect(x: 0, y: 0, width: W, height: H), format: .L8, colorSpace: nil)
    // grow the person by 24 px so hair edges and motion stay out of the wall samples
    let r = 24
    var rowGrown = [Bool](repeating: false, count: N)
    for y in 0..<H {
        var last = -10_000
        for x in 0..<W { if g[y * W + x] > 60 { last = x }; if x - last <= r { rowGrown[y * W + x] = true } }
        last = 10_000
        for x in stride(from: W - 1, through: 0, by: -1) { if g[y * W + x] > 60 { last = x }; if last - x <= r { rowGrown[y * W + x] = true } }
    }
    for x in 0..<W {
        var last = -10_000
        for y in 0..<H { if rowGrown[y * W + x] { last = y }; if y - last <= r { m[y * W + x] = true } }
        last = 10_000
        for y in stride(from: H - 1, through: 0, by: -1) { if rowGrown[y * W + x] { last = y }; if last - y <= r { m[y * W + x] = true } }
    }
    return m
}

// ---- 1. frames and person masks
var frames: [[UInt8]] = [], people: [[Bool]] = []
for t in times {
    guard let cg = try? gen.copyCGImage(at: CMTime(seconds: t, preferredTimescale: 6000), actualTime: nil) else { continue }
    frames.append(rgba(cg)); people.append(personMask(cg))
}
let F = frames.count
FileHandle.standardError.write("frames: \(F)\n".data(using: .utf8)!)

func luma(_ f: [UInt8], _ i: Int) -> Double { 0.299 * Double(f[4 * i]) + 0.587 * Double(f[4 * i + 1]) + 0.114 * Double(f[4 * i + 2]) }

// ---- 2. a smooth model of the wall from its darker, person-free pixels (degree-4 surface per channel)
func terms(_ x: Double, _ y: Double) -> [Double] {
    var t: [Double] = []
    for i in 0...4 { for j in 0...(4 - i) { t.append(pow(x, Double(i)) * pow(y, Double(j))) } }
    return t
}
let T = terms(0, 0).count
func solve(_ a: [[Double]], _ b: [Double]) -> [Double] {
    var m = a, v = b
    let n = v.count
    for c in 0..<n {
        var p = c
        for r in c..<n where abs(m[r][c]) > abs(m[p][c]) { p = r }
        m.swapAt(c, p); v.swapAt(c, p)
        for r in 0..<n where r != c {
            let f = m[r][c] / m[c][c]
            for k in c..<n { m[r][k] -= f * m[c][k] }
            v[r] -= f * v[c]
        }
    }
    return (0..<n).map { v[$0] / m[$0][$0] }
}
// samples: per grid cell, the darkest third of person-free values across frames (light only ever adds brightness)
var sx: [Double] = [], sy: [Double] = [], sv: [[Double]] = [[], [], []]
let scanRow = Int(scanFrom * Double(H))
for gy in stride(from: 4, to: Int(0.66 * Double(H)), by: 16) {
    for gx in stride(from: 4, to: W - 4, by: 16) {
        let i = gy * W + gx
        var vals: [(Double, Int)] = []
        for f in 0..<F where !people[f][i] { vals.append((luma(frames[f], i), f)) }
        if vals.count < 3 { continue }
        vals.sort { $0.0 < $1.0 }
        let keep = vals.prefix(max(1, vals.count / 3))
        if keep.map({ $0.0 }).reduce(0, +) / Double(keep.count) > 185 { continue }  // bed, pillows or light
        sx.append(Double(gx) / Double(W)); sy.append(Double(gy) / Double(H))
        for ch in 0..<3 { sv[ch].append(keep.map { Double(frames[$0.1][4 * i + ch]) }.reduce(0, +) / Double(keep.count)) }
    }
}
var coef: [[Double]] = []
for ch in 0..<3 {
    var a = [[Double]](repeating: [Double](repeating: 0, count: T), count: T), b = [Double](repeating: 0, count: T)
    for k in 0..<sx.count {
        let t = terms(sx[k], sy[k])
        for p in 0..<T { b[p] += t[p] * sv[ch][k]; for q in 0..<T { a[p][q] += t[p] * t[q] } }
    }
    for p in 0..<T { a[p][p] += 1e-6 }
    coef.append(solve(a, b))
}
func model(_ x: Int, _ y: Int, _ ch: Int) -> Double {
    let t = terms(Double(x) / Double(W), Double(y) / Double(H))
    return zip(t, coef[ch]).map(*).reduce(0, +)
}
var smooth = [Double](repeating: 0, count: N * 3)
for y in 0..<H { for x in 0..<W { for ch in 0..<3 { smooth[3 * (y * W + x) + ch] = model(x, y, ch) } } }

func boxBlur(_ a: [Double], _ r: Int) -> [Double] {
    var tmp = a, out = a
    for y in 0..<H {
        var s = 0.0
        for x in -r...r { s += a[y * W + min(max(x, 0), W - 1)] }
        for x in 0..<W {
            tmp[y * W + x] = s / Double(2 * r + 1)
            s += a[y * W + min(x + r + 1, W - 1)] - a[y * W + max(x - r, 0)]
        }
    }
    for x in 0..<W {
        var s = 0.0
        for y in -r...r { s += tmp[min(max(y, 0), H - 1) * W + x] }
        for y in 0..<H {
            out[y * W + x] = s / Double(2 * r + 1)
            s += tmp[min(y + r + 1, H - 1) * W + x] - tmp[max(y - r, 0) * W + x]
        }
    }
    return out
}
// ---- 3. real wall where it was clear: per pixel, median of frames where it's neither person nor lit
var plate = [Double](repeating: 0, count: N * 3)
var realShare = [Double](repeating: 0, count: N)
// lit areas of each frame, grown by about 24 px so their soft spill stays out too
var nearLight: [[Bool]] = []
for f in 0..<F {
    var lit = [Double](repeating: 0, count: N)
    for i in 0..<N {
        let m = 0.299 * smooth[3 * i] + 0.587 * smooth[3 * i + 1] + 0.114 * smooth[3 * i + 2]
        if luma(frames[f], i) > m + 6 { lit[i] = 1 }
    }
    nearLight.append(boxBlur(lit, 24).map { $0 > 0.01 })
}
for i in 0..<N {
    var good: [Int] = []
    for f in 0..<F where !people[f][i] && !nearLight[f][i] { good.append(f) }
    if good.count >= 3 {
        for ch in 0..<3 {
            let v = good.map { Double(frames[$0][4 * i + ch]) }.sorted()
            plate[3 * i + ch] = v[v.count / 3]
        }
        realShare[i] = 1
    } else {
        for ch in 0..<3 { plate[3 * i + ch] = smooth[3 * i + ch] }
    }
}
// soften the seam between real and filled wall: blur the share, then mix
let share = boxBlur(realShare, 12)
for i in 0..<N where share[i] < 1 {
    for ch in 0..<3 {
        let real = realShare[i] > 0 ? plate[3 * i + ch] : smooth[3 * i + ch]
        plate[3 * i + ch] = share[i] * real + (1 - share[i]) * smooth[3 * i + ch]
    }
}

// keep only the wall's fine texture from the real frames; the broad light comes from the smooth model
for ch in 0..<3 {
    let layer = (0..<N).map { plate[3 * $0 + ch] }
    let broad = boxBlur(layer, 30)
    for i in 0..<N { plate[3 * i + ch] = smooth[3 * i + ch] + max(-10, min(10, layer[i] - broad[i])) }
}

// ---- 4. where the wall ends: per column, the first row below scan-from that's much brighter than the wall (bed, headboard)
var bottom = [Int](repeating: H, count: W)
var known = [Bool](repeating: false, count: W)
for x in 0..<W {
    for y in scanRow..<H {
        let i = y * W + x
        var vals: [Double] = []
        for f in 0..<F where !people[f][i] { vals.append(luma(frames[f], i)) }
        if vals.count < 3 { break }  // the person covers it: fill from neighbours below
        vals.sort()
        let m = 0.299 * smooth[3 * i] + 0.587 * smooth[3 * i + 1] + 0.114 * smooth[3 * i + 2]
        if vals[vals.count / 2] > m + 28 { bottom[x] = y; known[x] = true; break }
    }
}
// columns hidden by the person: straight line between the nearest known columns
var lastKnown = -1
for x in 0..<W where known[x] {
    if lastKnown >= 0 && x - lastKnown > 1 {
        for k in (lastKnown + 1)..<x {
            let f = Double(k - lastKnown) / Double(x - lastKnown)
            bottom[k] = Int(Double(bottom[lastKnown]) * (1 - f) + Double(bottom[x]) * f)
        }
    }
    lastKnown = x
}
// light smoothing of the edge
var edge = bottom
for x in 0..<W {
    var s = 0, n = 0
    for k in max(0, x - 6)...min(W - 1, x + 6) { s += bottom[k]; n += 1 }
    edge[x] = s / n
}

// ---- 5. grain, alpha, and write at twice the size
let OW = W * 2, OH = H * 2
var out = [UInt8](repeating: 0, count: OW * OH * 4)
var rng = SystemRandomNumberGenerator()
func gauss() -> Double {
    let u1 = Double.random(in: 1e-9..<1, using: &rng), u2 = Double.random(in: 0..<1, using: &rng)
    return sqrt(-2 * log(u1)) * cos(2 * .pi * u2)
}
for oy in 0..<OH {
    let fy = (Double(oy) + 0.5) / 2 - 0.5
    let y0 = max(0, min(H - 2, Int(fy))), wy = fy - Double(y0)
    for ox in 0..<OW {
        let fx = (Double(ox) + 0.5) / 2 - 0.5
        let x0 = max(0, min(W - 2, Int(fx))), wx = fx - Double(x0)
        let grain = gauss() * 1.6
        for ch in 0..<3 {
            let a = plate[3 * (y0 * W + x0) + ch], b = plate[3 * (y0 * W + x0 + 1) + ch]
            let c = plate[3 * ((y0 + 1) * W + x0) + ch], d = plate[3 * ((y0 + 1) * W + x0 + 1) + ch]
            let v = (a * (1 - wx) + b * wx) * (1 - wy) + (c * (1 - wx) + d * wx) * wy + grain
            out[4 * (oy * OW + ox) + ch] = UInt8(max(0, min(255, v.rounded())))
        }
        let e = Double(edge[min(W - 1, ox / 2)]) * 2 - 8  // stop just above the bed
        let alpha = max(0, min(1, (e - Double(oy)) / 12 + 0.5))
        out[4 * (oy * OW + ox) + 3] = UInt8((alpha * 255).rounded())
    }
}
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: OW, pixelsHigh: OH, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
                           isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: OW * 4, bitsPerPixel: 32)!
out.withUnsafeBytes { memcpy(rep.bitmapData!, $0.baseAddress!, out.count) }
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: outPath))
FileHandle.standardError.write("wall ends between \(edge.min()!) and \(edge.max()!) px of \(H); \(realShare.filter { $0 > 0 }.count * 100 / N)% of pixels are real wall\n".data(using: .utf8)!)
