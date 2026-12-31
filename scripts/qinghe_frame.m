#import <Cocoa/Cocoa.h>

static NSString *arg(int argc, const char **argv, int i, NSString *fallback) {
    if (i >= argc || !argv[i]) return fallback;
    NSString *s = [[NSString alloc] initWithUTF8String:argv[i]];
    return s ?: fallback;
}
static void text(NSString *s, NSRect r, CGFloat size, NSColor *c, NSTextAlignment align) {
    if (!s.length) return;
    NSMutableParagraphStyle *p = [[NSMutableParagraphStyle alloc] init];
    p.alignment = align; p.lineBreakMode = NSLineBreakByCharWrapping; p.lineSpacing = 10;
    NSDictionary *a = @{NSFontAttributeName:[NSFont systemFontOfSize:size weight:NSFontWeightMedium], NSForegroundColorAttributeName:c, NSParagraphStyleAttributeName:p};
    [s drawInRect:r withAttributes:a];
}
int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc < 6) return 2;
        NSString *out = arg(argc,argv,1,@""); NSString *title=arg(argc,argv,2,@""); NSString *onscreen=arg(argc,argv,3,@""); NSString *visual=arg(argc,argv,4,@""); NSString *label=arg(argc,argv,5,@"");
        NSInteger w=1080,h=1920;
        NSBitmapImageRep *b=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:w pixelsHigh:h bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bitmapFormat:NSBitmapFormatAlphaFirst bytesPerRow:0 bitsPerPixel:0];
        NSGraphicsContext *gc=[NSGraphicsContext graphicsContextWithBitmapImageRep:b]; [NSGraphicsContext saveGraphicsState]; [NSGraphicsContext setCurrentContext:gc];
        [[NSColor colorWithCalibratedRed:.04 green:.07 blue:.23 alpha:1] setFill]; NSRectFill(NSMakeRect(0,0,w,h));
        [[NSColor colorWithCalibratedRed:.15 green:.20 blue:.40 alpha:.60] setStroke];
        for (int x=0;x<=w;x+=72) { NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(x,0)]; [p lineToPoint:NSMakePoint(x,h)]; p.lineWidth=1; [p stroke]; }
        for (int y=0;y<=h;y+=72) { NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(0,y)]; [p lineToPoint:NSMakePoint(w,y)]; p.lineWidth=1; [p stroke]; }
        [[NSColor colorWithCalibratedRed:.35 green:.42 blue:.72 alpha:.34] setFill];
        for (int x=18;x<w;x+=36) for (int y=18;y<h;y+=36) NSRectFill(NSMakeRect(x-2,y-2,4,4));
        NSColor *green=[NSColor colorWithCalibratedRed:.80 green:1.0 blue:.13 alpha:1]; NSColor *muted=[NSColor colorWithCalibratedRed:.62 green:.68 blue:.85 alpha:1];
        text(@"青禾电台  ·  热点拆解",NSMakeRect(70,1770,900,70),34,[NSColor whiteColor],NSTextAlignmentLeft);
        // Keep the title in the left safe column so the Qinghe host window
        // never covers the title on long Chinese headlines.
        text(title,NSMakeRect(70,1490,600,190),52,[NSColor whiteColor],NSTextAlignmentLeft);
        NSRect panel=NSMakeRect(60,900,960,420); [NSColor colorWithCalibratedRed:.02 green:.03 blue:.08 alpha:.82].setFill; [[NSBezierPath bezierPathWithRoundedRect:panel xRadius:28 yRadius:28] fill]; [green setStroke]; NSBezierPath *border=[NSBezierPath bezierPathWithRoundedRect:panel xRadius:28 yRadius:28]; border.lineWidth=5; [border stroke];
        text(onscreen,NSMakeRect(95,1010,890,250),68,green,NSTextAlignmentLeft);
        text(visual,NSMakeRect(70,620,940,220),34,[NSColor whiteColor],NSTextAlignmentLeft);
        text(label,NSMakeRect(70,80,400,50),30,muted,NSTextAlignmentLeft);
        text(@"先看事实，再做决定",NSMakeRect(70,30,500,45),28,muted,NSTextAlignmentLeft);
        [NSGraphicsContext restoreGraphicsState];
        NSData *png=[b representationUsingType:NSBitmapImageFileTypePNG properties:@{}]; return [png writeToFile:out atomically:YES]?0:4;
    }
}
