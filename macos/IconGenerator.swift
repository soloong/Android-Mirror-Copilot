import Cocoa
let folder = URL(fileURLWithPath: CommandLine.arguments[1])
for n in [16,32,128,256,512] {
    for scale in 1...2 {
        let size = n * scale
        let rep = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:size,pixelsHigh:size,bitsPerSample:8,
            samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:rep)
        let transform = NSAffineTransform()
        transform.scale(by: CGFloat(size)/1024)
        transform.concat()
        func shape(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ r:CGFloat) -> NSBezierPath {
            NSBezierPath(roundedRect:NSRect(x:x,y:y,width:w,height:h),xRadius:r,yRadius:r)
        }
        let base = shape(78,78,868,868,193)
        NSGradient(starting:NSColor(red:0.08,green:0.12,blue:0.35,alpha:1),
                   ending:NSColor(red:0.12,green:0.42,blue:0.96,alpha:1))!.draw(in:base,angle:65)
        NSColor.white.setStroke()
        let screen=shape(228,360,568,360,57)
        screen.lineWidth=47
        screen.stroke()
        NSColor.white.setFill()
        shape(370,247,284,45,22).fill()
        NSColor(red:0.27,green:1,blue:0.85,alpha:1).setFill()
        shape(161,516,702,48,24).fill()
        NSGraphicsContext.current=nil
        let name = "icon_\(n)x\(n)" + (scale==2 ? "@2x" : "") + ".png"
        try rep.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(name))
    }
}
