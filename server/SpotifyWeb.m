// Only the Spotify Chrome app's transport bar is eligible. No foreground keystrokes.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>

static id attribute(id element, NSString *key) {
    CFTypeRef result = NULL;
    if (AXUIElementCopyAttributeValue((__bridge AXUIElementRef)element, (__bridge CFStringRef)key, &result)
        != kAXErrorSuccess) return nil;
    return CFBridgingRelease(result);
}

static NSSet *names(id item) {
    NSMutableSet *values = [NSMutableSet set];
    for (NSString *key in @[@"AXTitle", @"AXDescription", @"AXLabel"]) {
        id value = attribute(item, key);
        if ([value isKindOfClass:NSString.class])
            [values addObject:[value stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet]];
    }
    return values;
}

static NSDictionary *transport(NSArray<NSSet *> *sets) {
    NSDictionary *labels = @{
        @"play": @[@"播放", @"Play"], @"pause": @[@"暂停", @"暫停", @"Pause"],
        @"previous": @[@"上一首", @"Previous", @"Previous track"],
        @"next": @[@"下一首", @"Next", @"Next track"]
    };
    NSMutableDictionary *indices = [NSMutableDictionary dictionary];
    for (NSUInteger i=0; i<sets.count; ++i) {
        for (NSString *action in labels) {
            if (![sets[i] intersectsSet:[NSSet setWithArray:labels[action]]]) continue;
            if (indices[action] || [indices.allValues containsObject:@(i)]) return nil;
            indices[action] = @(i);
        }
    }
    if (!indices[@"previous"] || !indices[@"next"] || !!indices[@"play"] == !!indices[@"pause"]) return nil;
    return indices;
}

static NSDictionary *controls(id app) {
    NSArray *windows = attribute(app, @"AXWindows");
    if (![windows isKindOfClass:NSArray.class]) return nil;
    NSMutableArray *queue = [NSMutableArray array];
    for (id window in windows) [queue addObject:@[window,@NO]];
    NSSet *groups = [NSSet setWithArray:@[@"播放器控制区域", @"播放器控制項", @"Player controls", @"Playback controls"]];
    for (NSUInteger i=0; i<MIN(queue.count,600); ++i) {
        id item = queue[i][0];
        BOOL trusted = [queue[i][1] boolValue];
        NSString *role = attribute(item, @"AXRole");
        if ([role isEqual:@"AXWebArea"]) {
            id url = attribute(item, @"AXURL");
            if ([url isKindOfClass:NSString.class]) url = [NSURL URLWithString:url];
            if (![url isKindOfClass:NSURL.class] || ![[url scheme] isEqual:@"https"] ||
                ![[url host] isEqual:@"open.spotify.com"]) continue;
            trusted = YES;
        }
        if (!role || [@[@"AXTable",@"AXRow",@"AXList"] containsObject:role]) continue;
        NSArray *children = attribute(item, @"AXChildren");
        if (![children isKindOfClass:NSArray.class]) continue;
        if (trusted && [names(item) intersectsSet:groups]) {
            NSMutableArray *buttons = [NSMutableArray array], *buttonNames = [NSMutableArray array];
            for (id child in children) {
                if (![attribute(child,@"AXRole") isEqual:@"AXButton"]) continue;
                [buttons addObject:child];
                [buttonNames addObject:names(child)];
            }
            NSDictionary *positions = transport(buttonNames);
            if (positions) {
                NSMutableDictionary *result = [NSMutableDictionary dictionary];
                for (NSString *key in positions) result[key] = buttons[[positions[key] unsignedIntegerValue]];
                return result;
            }
        }
        for (id child in children) {
            if (queue.count >= 1000) break;
            [queue addObject:@[child,@(trusted)]];
        }
    }
    return nil;
}

static const char *perform(NSString *bundle, NSString *action) {
    if (![bundle hasPrefix:@"com.google.Chrome.app."]) return "closed";
    NSRunningApplication *running = [NSRunningApplication runningApplicationsWithBundleIdentifier:bundle].firstObject;
    if (!running) return "closed";
    if (!AXIsProcessTrusted()) return "permission";
    id app = CFBridgingRelease(AXUIElementCreateApplication(running.processIdentifier));
    AXUIElementSetMessagingTimeout((__bridge AXUIElementRef)app,1);
    NSDictionary *buttons = controls(app);
    if (!buttons) return "missing";
    BOOL playing = buttons[@"pause"] != nil;
    if ([action isEqual:@"status"] || ([action isEqual:@"play"] && playing) ||
        ([action isEqual:@"pause"] && !playing)) return playing ? "playing" : "paused";
    id button = buttons[action];
    if (!button || ![attribute(button,@"AXEnabled") boolValue]) return "disabled";
    if (AXUIElementPerformAction((__bridge AXUIElementRef)button,kAXPressAction) != kAXErrorSuccess) return "unconfirmed";
    if ([action isEqual:@"next"] || [action isEqual:@"previous"]) return "sent";
    for (int i=0; i<5; ++i) {
        [NSThread sleepForTimeInterval:0.25];
        NSDictionary *updated = controls(app);
        if (updated && !updated[action]) return [action isEqual:@"play"] ? "playing" : "paused";
    }
    return "unconfirmed";
}

static NSDictionary *sample(NSArray *labels) {
    NSMutableArray *sets = [NSMutableArray array];
    for (id value in labels) [sets addObject:[NSSet setWithObject:value]];
    return transport(sets);
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc == 2 && !strcmp(argv[1],"--check-permission")) {
            puts(AXIsProcessTrusted() ? "granted" : "permission");
        } else if (argc == 2 && !strcmp(argv[1],"--test")) {
            if (![sample(@[@"上一首",@"播放",@"下一首"])[@"play"] isEqual:@1] ||
                ![sample(@[@"Previous",@"Pause",@"Next"])[@"pause"] isEqual:@1] ||
                sample(@[@"播放"]) || sample(@[@"上一首",@"播放",@"暂停",@"下一首"]) ||
                sample(@[@"上一首",@"播放",@"播放",@"下一首"])) return 1;
            puts("transport tests passed");
        } else if (argc == 3) {
            puts(perform(@(argv[1]),@(argv[2])));
        } else return 2;
    }
}
