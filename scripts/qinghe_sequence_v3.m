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
    p.alignment = align; p.lineBreakMode = wrap ? NSLineBreakByCharWrapping : NSLineBreakByClipping; p.lineSpacing = 5;
    NSDictionary *attrs = @{NSFontAttributeName:[NSFont systemFontOfSize:size weight:NSFontWeightBold], NSForegroundColorAttributeName:color, NSParagraphStyleAttributeName:p};
    [s drawInRect:r withAttributes:attrs];
}
static CGFloat fitSize(NSString *s, CGFloat maxWidth, CGFloat base) {
    CGFloat size = base;
    while (size > 24) {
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
static void line(CGFloat x1, CGFloat y1, CGFloat x2, CGFloat y2, CGFloat width, NSColor *c) {
    [c setStroke]; NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(x1,y1)]; [p lineToPoint:NSMakePoint(x2,y2)]; p.lineWidth=width; [p stroke];
}
static void sparkle(CGFloat x, CGFloat y, CGFloat r, NSColor *c) {
    [c setFill]; NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(x,y+r)]; [p lineToPoint:NSMakePoint(x+r*.23,y+r*.23)]; [p lineToPoint:NSMakePoint(x+r,y)]; [p lineToPoint:NSMakePoint(x+r*.23,y-r*.23)]; [p lineToPoint:NSMakePoint(x,y-r)]; [p lineToPoint:NSMakePoint(x-r*.23,y-r*.23)]; [p lineToPoint:NSMakePoint(x-r,y)]; [p lineToPoint:NSMakePoint(x-r*.23,y+r*.23)]; [p closePath]; [p fill];
}
static void logoMarks(BOOL dark) {
    NSColor *ink=dark?rgb(.04,.16,.18,1):[NSColor whiteColor];
    NSColor *shadow=dark?rgb(0,0,0,.16):rgb(0,0,0,.35);
    drawText(@"◈  BeeMedia  |  蜂羽映境",NSMakeRect(54,1784,470,58),29,shadow,NSTextAlignmentLeft,NO);
    drawText(@"◈  BeeMedia  |  蜂羽映境",NSMakeRect(50,1790,470,58),29,ink,NSTextAlignmentLeft,NO);
    drawText(@"◉  青禾",NSMakeRect(820,1790,210,58),34,shadow,NSTextAlignmentRight,NO);
    drawText(@"◉  青禾",NSMakeRect(814,1796,210,58),34,ink,NSTextAlignmentRight,NO);
}
static void drawBurst(CGFloat phase, NSInteger w, NSInteger h) {
    [rgb(.20,.055,.40,1) setFill]; NSRectFill(NSMakeRect(0,0,w,h));
    CGFloat cx=w*.50, cy=h*.48;
    NSArray *colors=@[rgb(.29,.08,.54,1),rgb(.40,.13,.66,1),rgb(.18,.04,.37,1),rgb(.53,.20,.72,1)];
    for (int i=0;i<18;i++) {
        CGFloat a0=(CGFloat)i/18.0*2*M_PI + phase*.18, a1=(CGFloat)(i+1)/18.0*2*M_PI + phase*.18;
        NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(cx,cy)];
        [p lineToPoint:NSMakePoint(cx+cos(a0)*w*1.6,cy+sin(a0)*h*1.6)]; [p lineToPoint:NSMakePoint(cx+cos(a1)*w*1.6,cy+sin(a1)*h*1.6)]; [p closePath]; [colors[i%colors.count] setFill]; [p fill];
    }
    for (int i=0;i<12;i++) line(0,150+i*145+sin(phase*2*M_PI+i)*8,w,150+i*145+sin(phase*2*M_PI+i)*8,2,rgb(1,1,1,.10));
    sparkle(90,1590,18,rgb(1,.76,.91,.95)); sparkle(1000,1580,16,rgb(1,.76,.91,.95)); sparkle(180,820,12,rgb(1,.76,.91,.85)); sparkle(920,700,13,rgb(1,.76,.91,.85));
}
static void drawEditorial(CGFloat phase, NSInteger w, NSInteger h) {
    [rgb(.91,.86,.73,1) setFill]; NSRectFill(NSMakeRect(0,0,w,h));
    [rgb(.03,.22,.25,1) setFill]; NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:NSMakePoint(0,0)]; [p lineToPoint:NSMakePoint(w*.72,0)]; [p lineToPoint:NSMakePoint(w,h*.73)]; [p lineToPoint:NSMakePoint(w,h)]; [p lineToPoint:NSMakePoint(0,h)]; [p closePath]; [p fill];
    [rgb(.95,.55,.18,.85) setFill]; NSRectFill(NSMakeRect(0,h*.48+sin(phase*2*M_PI)*15,w,8));
    for(int i=0;i<8;i++) line(70+i*140,120,220+i*140,h-120,2,rgb(1,1,1,.12));
    for(int i=0;i<5;i++) { [rgb(.95,.55,.18,.9) setFill]; NSRectFill(NSMakeRect(76+i*48,1320,24,24)); }
}
int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc < 8) return 2;
        NSString *outDir=arg(argc,argv,1,@""); NSString *title=arg(argc,argv,2,@""); NSString *onscreen=arg(argc,argv,3,@""); NSString *visual=arg(argc,argv,4,@""); NSString *label=arg(argc,argv,5,@""); NSString *theme=arg(argc,argv,6,@"burst"); NSInteger frames=[arg(argc,argv,7,@"1") integerValue]; if(frames<1)frames=1;
        NSInteger w=1080,h=1920; NSFileManager *fm=[NSFileManager defaultManager]; [fm createDirectoryAtPath:outDir withIntermediateDirectories:YES attributes:nil error:nil];
                BOOL burst=[theme isEqualToString:@"burst"]; NSColor *accent=burst?rgb(.90,1,.18,1):rgb(.98,.62,.16,1); NSColor *ink=[NSColor whiteColor]; NSColor *panel=burst?rgb(.025,.02,.12,.92):rgb(.96,.92,.82,.96); NSColor *secondary=burst?rgb(1,.50,.75,1):rgb(.05,.72,.70,1);
        NSInteger shot=1; NSArray *parts=[label componentsSeparatedByString:@"/"]; if(parts.count>0)shot=[parts[0] integerValue]; NSInteger total=parts.count>1?[parts[1] integerValue]:6;
        for(NSInteger i=0;i<frames;i++) {
            @autoreleasepool {
                CGFloat p=frames<=1?1:(CGFloat)i/(CGFloat)(frames-1); CGFloat ease=1-pow(1-p,3);
                NSBitmapImageRep *b=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:w pixelsHigh:h bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bitmapFormat:NSBitmapFormatAlphaFirst bytesPerRow:0 bitsPerPixel:0]; NSGraphicsContext *gc=[NSGraphicsContext graphicsContextWithBitmapImageRep:b]; [NSGraphicsContext saveGraphicsState]; [NSGraphicsContext setCurrentContext:gc];
                if(burst) drawBurst(p,w,h); else drawEditorial(p,w,h); logoMarks(NO);
                CGFloat titleSize=fitSize(title,620,burst?48:45); drawText(title,NSMakeRect(52-(1-ease)*30,1490,620,190),titleSize,ink,NSTextAlignmentLeft,YES);
                NSString *tag=burst?@"热点拆解  ·  先看规则":@"生活机制  ·  先看公告"; roundRect(NSMakeRect(54,1320,360,76),20,secondary,nil,0); drawText(tag,NSMakeRect(78,1338,320,42),27,burst?rgb(.10,.03,.18,1):rgb(.03,.18,.20,1),NSTextAlignmentLeft,NO);
                CGFloat cardY=720+(1-ease)*40; NSRect card=NSMakeRect(54,cardY,972,470); roundRect(card,36,panel,accent,6);
                CGFloat bar=shot<=total?920.0*((CGFloat)shot/(CGFloat)total):920; if(burst){ [secondary setFill]; NSRectFill(NSMakeRect(88,cardY+30,bar,9)); } else { [accent setFill]; NSRectFill(NSMakeRect(88,cardY+30,bar,9)); }
                NSString *cardText=[onscreen stringByReplacingOccurrencesOfString:@"｜" withString:@"  ·  "]; CGFloat fs=fitSize([cardText stringByReplacingOccurrencesOfString:@"\n" withString:@""],850,burst?64:56); drawText(cardText,NSMakeRect(94,cardY+150,860,245),fs,accent,NSTextAlignmentLeft,[cardText containsString:@"\n"]);
                if(burst){ for(int d=0;d<5;d++){ CGFloat x=110+d*52; NSColor *dc=(d<((shot+1)%6))?secondary:rgb(1,1,1,.35); [dc setFill]; NSRectFill(NSMakeRect(x,1240,20,20)); } }
                else { drawText(@"机制",NSMakeRect(100,610,180,50),30,rgb(.95,.55,.18,1),NSTextAlignmentLeft,NO); drawText(@"公告",NSMakeRect(430,610,180,50),30,rgb(.05,.72,.70,1),NSTextAlignmentLeft,NO); drawText(@"行程",NSMakeRect(760,610,180,50),30,rgb(.95,.55,.18,1),NSTextAlignmentLeft,NO); line(260,635,420,635,5,rgb(.95,.55,.18,1)); line(590,635,750,635,5,rgb(.05,.72,.70,1)); NSArray *a=@[ @"预计", @"每10个工作日", @"49元/吨", @"今天出城", @"官方公告", @"机制" ]; NSArray *b2=@[ @"正式调价", @"发布日24时", @"不作调整", @"只是热搜", @"最终价格", @"按行程" ]; NSString *la=a[MAX(0,MIN(shot-1,(NSInteger)a.count-1))]; NSString *lb=b2[MAX(0,MIN(shot-1,(NSInteger)b2.count-1))]; roundRect(NSMakeRect(88,cardY+70,420,92),18,rgb(.03,.22,.25,.95),rgb(.05,.72,.70,1),3); roundRect(NSMakeRect(540,cardY+70,420,92),18,rgb(.99,.94,.82,.95),rgb(.95,.55,.18,1),3); drawText(la,NSMakeRect(112,cardY+98,370,42),29,[NSColor whiteColor],NSTextAlignmentLeft,NO); drawText(lb,NSMakeRect(564,cardY+98,370,42),29,rgb(.03,.22,.25,1),NSTextAlignmentLeft,NO); }
                drawText(visual,NSMakeRect(72,440,930,150),32,burst?rgb(1,1,1,.90):rgb(.96,.92,.82,1),NSTextAlignmentLeft,YES);
                NSString *note=burst?@"先看事实，再做决定":@"先看机制，再看公告"; drawText(note,NSMakeRect(72,92,500,42),28,burst?rgb(.76,.70,.94,1):rgb(.95,.55,.18,1),NSTextAlignmentLeft,NO);
                [NSGraphicsContext restoreGraphicsState]; NSData *png=[b representationUsingType:NSBitmapImageFileTypePNG properties:@{}]; NSString *path=[outDir stringByAppendingPathComponent:[NSString stringWithFormat:@"frame-%06ld.png",(long)i]]; [png writeToFile:path atomically:YES];
            }
        }
        return 0;
    }
}
