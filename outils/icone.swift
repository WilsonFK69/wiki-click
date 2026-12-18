// Dessine l'icône de Wiki Click : un W (police Hoefler Text, façon Wikipédia) et un curseur qui clique.
//
// Compilation :  swiftc -O outils/icone.swift -o /tmp/icone
// Utilisation :  /tmp/icone web <taille> <sortie.png>       icône carrée pleine (site, iPhone, Android)
//                /tmp/icone maskable <taille> <sortie.png>  avec marge (Android découpe les icônes en rond)
//                /tmp/icone mac <taille> <sortie.png>       carré arrondi avec ombre (application Mac)
import CoreGraphics
import CoreText
import Foundation
import ImageIO
import UniformTypeIdentifiers

let fontURL = URL(fileURLWithPath: "/System/Library/Fonts/Supplemental/Hoefler Text.ttc") as CFURL
CTFontManagerRegisterFontsForURL(fontURL, .process, nil)
let fontDesc = (CTFontManagerCreateFontDescriptorsFromURL(fontURL) as! [CTFontDescriptor])[0]

let white = CGColor(red: 1, green: 1, blue: 1, alpha: 1)
let black = CGColor(red: 0, green: 0, blue: 0, alpha: 1)

// Proportions retenues (proposition « A ») : largeur du W = 80 % de l'icône, curseur = 24 %
let wWidth: CGFloat = 0.80, cursorSize: CGFloat = 0.24

/// Dessine l'icône dans le carré (x, y, n), repère y vers le bas.
func drawIcon(_ ctx: CGContext, x: CGFloat, y: CGFloat, n: CGFloat, rounded: Bool) {
  ctx.saveGState()
  ctx.translateBy(x: x, y: y)
  let rect = CGRect(x: 0, y: 0, width: n, height: n)
  if rounded {
    ctx.addPath(CGPath(roundedRect: rect, cornerWidth: n * 0.225, cornerHeight: n * 0.225, transform: nil))
    ctx.clip()
  }
  ctx.setFillColor(white); ctx.fill(rect)

  // Le W, centré, mis à l'échelle pour occuper wWidth de la largeur
  let probe = CTLineCreateWithAttributedString(CFAttributedStringCreate(nil, "W" as CFString,
                [kCTFontAttributeName: CTFontCreateWithFontDescriptor(fontDesc, 100, nil)] as CFDictionary))
  let size = 100 * wWidth * n / CTLineGetBoundsWithOptions(probe, .useGlyphPathBounds).width
  let line = CTLineCreateWithAttributedString(CFAttributedStringCreate(nil, "W" as CFString,
               [kCTFontAttributeName: CTFontCreateWithFontDescriptor(fontDesc, size, nil),
                kCTForegroundColorAttributeName: black] as CFDictionary))
  let b = CTLineGetBoundsWithOptions(line, .useGlyphPathBounds)
  ctx.saveGState()
  ctx.textMatrix = CGAffineTransform(scaleX: 1, y: -1)
  ctx.textPosition = CGPoint(x: n / 2 - b.midX, y: n / 2 + b.midY)
  CTLineDraw(line, ctx)
  ctx.restoreGState()

  // Le curseur : pointe posée sur le trait droit du W
  let left = n / 2 - b.width / 2, top = n / 2 - b.height / 2
  let tip = CGPoint(x: left + b.width * 0.66, y: top + b.height * 0.70)
  let k = cursorSize * n
  let pts: [(CGFloat, CGFloat)] = [(0, 0.74), (0.18, 0.575), (0.31, 0.87), (0.44, 0.815), (0.31, 0.53), (0.54, 0.53)]
  let arrow = CGMutablePath()
  arrow.move(to: tip)
  for p in pts { arrow.addLine(to: CGPoint(x: tip.x + p.0 * k, y: tip.y + p.1 * k)) }
  arrow.closeSubpath()
  ctx.saveGState()
  ctx.setShadow(offset: CGSize(width: k * 0.02, height: k * 0.035), blur: k * 0.08, color: CGColor(red: 0, green: 0, blue: 0, alpha: 0.35))
  ctx.addPath(arrow); ctx.setFillColor(white); ctx.fillPath()
  ctx.restoreGState()
  ctx.addPath(arrow); ctx.setStrokeColor(black); ctx.setLineWidth(max(1, k * 0.065)); ctx.setLineJoin(.round); ctx.strokePath()
  ctx.restoreGState()
}

let args = CommandLine.arguments
guard args.count == 4, let sizeArg = Double(args[2]) else {
  print("Utilisation : icone web|maskable|mac <taille> <sortie.png>"); exit(1)
}
let mode = args[1], N = CGFloat(sizeArg)
let ctx = CGContext(data: nil, width: Int(N), height: Int(N), bitsPerComponent: 8, bytesPerRow: 0,
                    space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
ctx.translateBy(x: 0, y: N); ctx.scaleBy(x: 1, y: -1)

switch mode {
case "web":
  drawIcon(ctx, x: 0, y: 0, n: N, rounded: false)
case "maskable":
  ctx.setFillColor(white); ctx.fill(CGRect(x: 0, y: 0, width: N, height: N))
  drawIcon(ctx, x: N * 0.1, y: N * 0.1, n: N * 0.8, rounded: false)
case "mac":
  // Grille des icônes macOS : carré arrondi d'environ 80 % de la taille, avec une ombre douce
  let inset = N * 0.0977, side = N - 2 * inset
  let shape = CGPath(roundedRect: CGRect(x: inset, y: inset, width: side, height: side),
                     cornerWidth: side * 0.225, cornerHeight: side * 0.225, transform: nil)
  ctx.saveGState()
  ctx.setShadow(offset: CGSize(width: 0, height: N * 0.012), blur: N * 0.03, color: CGColor(red: 0, green: 0, blue: 0, alpha: 0.3))
  ctx.addPath(shape); ctx.setFillColor(white); ctx.fillPath()
  ctx.restoreGState()
  drawIcon(ctx, x: inset, y: inset, n: side, rounded: true)
  ctx.addPath(shape); ctx.setStrokeColor(CGColor(red: 0, green: 0, blue: 0, alpha: 0.12)); ctx.setLineWidth(max(1, N / 512)); ctx.strokePath()
default:
  print("Mode inconnu : \(mode)"); exit(1)
}

let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: args[3]) as CFURL, UTType.png.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(dest, ctx.makeImage()!, nil)
CGImageDestinationFinalize(dest)
