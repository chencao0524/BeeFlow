#import <Cocoa/Cocoa.h>

static NSString *argument(int argc, const char **argv, int index, NSString *fallback) {
    if (index >= argc || argv[index] == NULL) return fallback;
    NSString *value = [[NSString alloc] initWithUTF8String:argv[index]];
    return value ?: fallback;
}

static void drawText(NSString *text, NSRect rect, CGFloat size, NSColor *color, BOOL bold) {
    NSFont *font = bold
        ? [NSFont boldSystemFontOfSize:size]
        : [NSFont systemFontOfSize:size];
    NSDictionary *attributes = @{
        NSFontAttributeName: font,
        NSForegroundColorAttributeName: color,
        NSParagraphStyleAttributeName: ({
            NSMutableParagraphStyle *style = [[NSMutableParagraphStyle alloc] init];
            style.alignment = NSTextAlignmentCenter;
            style.lineBreakMode = NSLineBreakByCharWrapping;
            style;
        })
    };
    [text drawInRect:rect withAttributes:attributes];
}

static void drawTextLeft(NSString *text, NSRect rect, CGFloat size, NSColor *color, BOOL bold) {
    NSFont *font = bold
        ? [NSFont boldSystemFontOfSize:size]
        : [NSFont systemFontOfSize:size];
    NSDictionary *attributes = @{
        NSFontAttributeName: font,
        NSForegroundColorAttributeName: color,
        NSParagraphStyleAttributeName: ({
            NSMutableParagraphStyle *style = [[NSMutableParagraphStyle alloc] init];
            style.alignment = NSTextAlignmentLeft;
            style.lineBreakMode = NSLineBreakByCharWrapping;
            style;
        })
    };
    [text drawInRect:rect withAttributes:attributes];
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc < 4) return 2;
        NSString *output = argument(argc, argv, 1, @"");
        NSString *title = argument(argc, argv, 2, @"试拍标题");
        NSInteger phase = [argument(argc, argv, 3, @"0") integerValue];
        // The original pilot helper was landscape-only.  v2 passes the plan's
        // canvas and shot content so the render cannot silently fall back to a
        // generic 16:9 card.  Keeping the old defaults preserves legacy pilots.
        NSInteger width = [argument(argc, argv, 4, @"1920") integerValue];
        NSInteger height = [argument(argc, argv, 5, @"1080") integerValue];
        if (width < 320 || height < 320) return 2;
        NSString *onscreen = argument(argc, argv, 6, @"");
        NSString *visual = argument(argc, argv, 7, @"");
        NSString *templateID = argument(argc, argv, 8, @"");
        NSString *shotLabel = argument(argc, argv, 9, @"");
        NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc]
            initWithBitmapDataPlanes:NULL
            pixelsWide:width
            pixelsHigh:height
            bitsPerSample:8
            samplesPerPixel:4
            hasAlpha:YES
            isPlanar:NO
            colorSpaceName:NSDeviceRGBColorSpace
            bitmapFormat:NSBitmapFormatAlphaFirst
            bytesPerRow:0
            bitsPerPixel:0];
        if (!bitmap) return 3;
        NSGraphicsContext *context = [NSGraphicsContext graphicsContextWithBitmapImageRep:bitmap];
        [NSGraphicsContext saveGraphicsState];
        [NSGraphicsContext setCurrentContext:context];

        [[NSColor colorWithCalibratedRed:0.058 green:0.090 blue:0.125 alpha:1.0] setFill];
        NSRectFill(NSMakeRect(0, 0, width, height));
        [[NSColor colorWithCalibratedRed:0.12 green:0.20 blue:0.27 alpha:1.0] setFill];
        NSRectFill(NSMakeRect(0, 0, width, 8));

        CGFloat margin = width * 0.10;
        CGFloat contentWidth = width - margin * 2;
        CGFloat scale = MIN(width / 1920.0, height / 1080.0);
        CGFloat headSize = MAX(24, 34 * scale);
        CGFloat titleSize = MAX(34, 62 * scale);
        CGFloat bodySize = MAX(24, 34 * scale);
        drawTextLeft(templateID.length ? [NSString stringWithFormat:@"模板 %@ · 脚本驱动镜头", templateID] : @"BeeFlow · 脚本驱动镜头",
                     NSMakeRect(margin, height - margin - headSize * 1.8, contentWidth, headSize * 1.4), headSize,
                     [NSColor colorWithCalibratedRed:0.41 green:0.84 blue:0.78 alpha:1.0], YES);
        drawText(title, NSMakeRect(margin, height * 0.56, contentWidth, height * 0.20), titleSize, [NSColor whiteColor], YES);
        if (shotLabel.length) {
            drawTextLeft(shotLabel, NSMakeRect(margin, height * 0.50, contentWidth, bodySize * 1.3), bodySize,
                         [NSColor colorWithCalibratedWhite:0.72 alpha:1.0], YES);
        }
        if (onscreen.length) {
            [[NSColor colorWithCalibratedRed:0.95 green:0.78 blue:0.39 alpha:1.0] setFill];
            NSRectFill(NSMakeRect(margin, height * 0.35, contentWidth, height * 0.09));
            drawText(onscreen, NSMakeRect(margin + 24, height * 0.355, contentWidth - 48, height * 0.08), bodySize, 
                     [NSColor colorWithCalibratedRed:0.06 green:0.09 blue:0.13 alpha:1.0], YES);
        }
        if (visual.length) {
            drawTextLeft([NSString stringWithFormat:@"画面：%@", visual], NSMakeRect(margin, height * 0.22, contentWidth, height * 0.10), bodySize,
                         [NSColor colorWithCalibratedWhite:0.86 alpha:1.0], NO);
        }

        NSArray *labels = @[@"问题", @"解释", @"落点"];
        NSArray *colors = @[
            [NSColor colorWithCalibratedRed:0.41 green:0.84 blue:0.78 alpha:1.0],
            [NSColor colorWithCalibratedRed:0.95 green:0.78 blue:0.39 alpha:1.0],
            [NSColor colorWithCalibratedRed:0.95 green:0.55 blue:0.51 alpha:1.0]
        ];
        CGFloat boxW = width * 0.20;
        CGFloat gap = (width - boxW * 3) / 4.0;
        for (NSInteger i = 0; i < 3; i++) {
            if (phase < i + 1) continue;
            CGFloat x = gap + i * (boxW + gap);
            [colors[i] setFill];
            NSRectFill(NSMakeRect(x, height * 0.09, boxW, height * 0.08));
            drawText(labels[i], NSMakeRect(x, height * 0.105, boxW, height * 0.04), bodySize,
                     [NSColor colorWithCalibratedRed:0.06 green:0.09 blue:0.13 alpha:1.0], YES);
        }
        [NSGraphicsContext restoreGraphicsState];
        NSData *png = [bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
        if (![png writeToFile:output atomically:YES]) return 4;
    }
    return 0;
}
