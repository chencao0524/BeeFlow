#import <Cocoa/Cocoa.h>

static NSString *arg(int argc, const char **argv, int i, NSString *fallback) {
    if (i >= argc || !argv[i]) return fallback;
    NSString *s = [[NSString alloc] initWithUTF8String:argv[i]];
    return s ?: fallback;
}
static NSColor *rgb(CGFloat r, CGFloat g, CGFloat b, CGFloat a) { return [NSColor colorWithCalibratedRed:r green:g blue:b alpha:a]; }
static void drawText(NSString *s, NSRect r, CGFloat size, NSColor *color, NSTextAlignment align, BOOL wrap) {
    if (!s.length) return;
    NSMutableParagraphStyle *p = [[NSMutableParagraphStyle alloc] init];
    p.alignment = align; p.lineBreakMode = wrap ? NSLineBreakByCharWrapping : NSLineBreakByClipping; p.lineSpacing = 8;
    NSDictionary *attrs = @{NSFontAttributeName:[NSFont systemFontOfSize:size weight:NSFontWeightBold], NSForegroundColorAttributeName:color, NSParagraphStyleAttributeName:p};
    [s drawInRect:r withAttributes:attrs];
}
static CGFloat fitSize(NSString *s, CGFloat maxWidth, CGFloat base) {
    CGFloat size = base;
    while (size > 28) {
        NSDictionary *attrs = @{NSFontAttributeName:[NSFont systemFontOfSize:size weight:NSFontWeightBold]};
        if ([s sizeWithAttributes:attrs].width <= maxWidth) break;
        size -= 1;
    }
    return size;
}
static void roundRect(NSRect r, CGFloat radius, NSColor *fill, NSColor *stroke, CGFloat line) {
    if (fill) { [fill setFill]; [[NSBezierPath bezierPathWithRoundedRect:r xRadius:radius yRadius:radius] fill]; }
    if (stroke) { [stroke setStroke]; NSBezierPath *p=[NSBezierPath bezierPathWithRoundedRect:r xRadius:radius yRadius:radius]; p.lineWidth=line; [p stroke]; }
}
static void drawPurple(CGFloat phase, NSInteger w, NSInteger h) {
    [rgb(.10,.035,.22,1) setFill]; NSRectFill(NSMakeRect(0,0,w,h));
    CGFloat cx=w*.5, cy=h*.52;
    NSArray *colors=@[rgb(.25,.08,.48,1),rgb(.36,.12,.58,1),rgb(.16,.04,.33,1),rgb(.45,.16,.64,1)];
    for (int i=0;i<16;i++) {
        CGFloat a0=(CGFloat)i/16.0*2*M_PI + phase*.35, a1=(CGFloat)(i+1)/16.0*2*M_PI + phase*.35;
        NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(cx,cy)];
        [p lineToPoint:NSMakePoint(cx+cos(a0)*w*1.5,cy+sin(a0)*h*1.5)];
        [p lineToPoint:NSMakePoint(cx+cos(a1)*w*1.5,cy+sin(a1)*h*1.5)]; [p closePath];
        [colors[i%colors.count] setFill]; [p fill];
    }
    [[rgb(1,1,1,.10) colorWithAlphaComponent:.10] setStroke];
    for (int i=0;i<12;i++) { CGFloat y=120+i*145+sin(phase*2*M_PI+i)*7; NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(0,y)]; [p lineToPoint:NSMakePoint(w,y)]; p.lineWidth=2; [p stroke]; }
}
static void drawAmber(CGFloat phase, NSInteger w, NSInteger h) {
    [rgb(.035,.10,.16,1) setFill]; NSRectFill(NSMakeRect(0,0,w,h));
    [rgb(.10,.25,.32,.55) setFill];
    for (int i=-5;i<12;i++) { CGFloat x=i*190+phase*120; NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(x,0)]; [p lineToPoint:NSMakePoint(x+360,0)]; [p lineToPoint:NSMakePoint(x-260,h)]; [p lineToPoint:NSMakePoint(x-620,h)]; [p closePath]; [p fill]; }
    [rgb(.95,.58,.12,.30) setStroke];
    for (int x=40;x<w;x+=80) { NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(x,0)]; [p lineToPoint:NSMakePoint(x,h)]; p.lineWidth=1; [p stroke]; }
    for (int y=40;y<h;y+=80) { NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(0,y)]; [p lineToPoint:NSMakePoint(w,y)]; p.lineWidth=1; [p stroke]; }
    [rgb(.98,.68,.16,.25) setFill]; NSRectFill(NSMakeRect(0, h*.44+sin(phase*2*M_PI)*20, w, 4));
}
int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc < 8) return 2;
        NSString *outDir=arg(argc,argv,1,@""); NSString *title=arg(argc,argv,2,@""); NSString *onscreen=arg(argc,argv,3,@""); NSString *visual=arg(argc,argv,4,@""); NSString *label=arg(argc,argv,5,@""); NSString *theme=arg(argc,argv,6,@"purple"); NSInteger frames=[arg(argc,argv,7,@"1") integerValue]; if (frames<1) frames=1;
        NSInteger w=1080,h=1920; NSFileManager *fm=[NSFileManager defaultManager]; [fm createDirectoryAtPath:outDir withIntermediateDirectories:YES attributes:nil error:nil];
        for (NSInteger i=0;i<frames;i++) {
            @autoreleasepool {
                CGFloat p=frames<=1?1:(CGFloat)i/(CGFloat)(frames-1); CGFloat ease=p<.35?(p/.35):1; ease=1-pow(1-ease,3);
                NSBitmapImageRep *b=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:w pixelsHigh:h bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bitmapFormat:NSBitmapFormatAlphaFirst bytesPerRow:0 bitsPerPixel:0];
                NSGraphicsContext *gc=[NSGraphicsContext graphicsContextWithBitmapImageRep:b]; [NSGraphicsContext saveGraphicsState]; [NSGraphicsContext setCurrentContext:gc];
                if ([theme isEqualToString:@"amber"]) drawAmber(p,w,h); else drawPurple(p,w,h);
                NSColor *accent=[theme isEqualToString:@"amber"]?rgb(.98,.68,.16,1):rgb(.86,1,.18,1);
                NSColor *accent2=[theme isEqualToString:@"amber"]?rgb(.27,.95,.85,1):rgb(1,.54,.78,1);
                drawText([theme isEqualToString:@"amber"]?@"青禾电台  ·  生活机制":@"青禾电台  ·  热点拆解", NSMakeRect(70,1770,900,70),34,[NSColor whiteColor],NSTextAlignmentLeft,NO);
                CGFloat tx=70-(1-ease)*40; CGFloat titleSize=fitSize(title,620,48); drawText(title,NSMakeRect(tx,1490,620,190),titleSize,[NSColor whiteColor],NSTextAlignmentLeft,YES);
                CGFloat cardY=880+(1-ease)*42; NSRect panel=NSMakeRect(60,cardY,960,430); roundRect(panel,30,rgb(.015,.02,.08,.86),accent,5);
                NSRect stripe=NSMakeRect(92,cardY+18,850*ease,7); [accent2 setFill]; NSRectFill(stripe);
                BOOL multiline=[onscreen containsString:@"\n"]; CGFloat fs=fitSize([onscreen stringByReplacingOccurrencesOfString:@"\n" withString:@""], 865, multiline?62:68);
                drawText(onscreen,NSMakeRect(95,cardY+120,870,245),fs,accent,NSTextAlignmentLeft,multiline);
                drawText(visual,NSMakeRect(70,620,940,220),34,[NSColor colorWithCalibratedWhite:1 alpha:.92*ease],NSTextAlignmentLeft,YES);
                drawText(label,NSMakeRect(70,80,500,50),30,rgb(.70,.78,.95,1),NSTextAlignmentLeft,NO);
                drawText([theme isEqualToString:@"amber"]?@"先看机制，再看公告":@"先看事实，再做决定",NSMakeRect(70,30,600,45),28,rgb(.70,.78,.95,1),NSTextAlignmentLeft,NO);
                for (int d=0;d<5;d++) { CGFloat x=80+d*44; NSColor *c=(d<((int)(p*5)+1))?accent2:rgb(1,1,1,.35); [c setFill]; NSRectFill(NSMakeRect(x,1510,18,18)); }
                [NSGraphicsContext restoreGraphicsState];
                NSData *png=[b representationUsingType:NSBitmapImageFileTypePNG properties:@{}]; NSString *path=[outDir stringByAppendingPathComponent:[NSString stringWithFormat:@"frame-%06ld.png",(long)i]]; [png writeToFile:path atomically:YES];
            }
        }
        return 0;
    }
}
