/* Exercise both OS clipboard APIs with fixture text and restore all original
 * pasteboard item types. This performs no synthetic keyboard or mouse input. */
#import <AppKit/AppKit.h>
#include <stdio.h>

int main(int argc, const char **argv)
{
    @autoreleasepool {
        if (argc != 4) return 2;
        NSPasteboard *board = NSPasteboard.generalPasteboard;
        NSMutableArray<NSPasteboardItem *> *saved = [NSMutableArray new];
        for (NSPasteboardItem *item in board.pasteboardItems) {
            NSPasteboardItem *copy = [NSPasteboardItem new];
            for (NSPasteboardType type in item.types) {
                NSData *data = [item dataForType:type];
                if (data) [copy setData:data forType:type];
            }
            // Some owners advertise transient promises with no readable data.
            // Preserve all data that the original owner actually supplies;
            // an expired promise with no data contributes no restorable item.
            if (copy.types.count) [saved addObject:copy];
        }
        NSString *result = [NSString stringWithUTF8String:argv[3]];
        NSString *windows = [@"Z:" stringByAppendingString:[result stringByReplacingOccurrencesOfString:@"/" withString:@"\\"]];
        NSTask *task = [NSTask new]; task.executableURL = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        NSMutableDictionary *environment = [NSProcessInfo.processInfo.environment mutableCopy];
        NSString *helper = environment[@"BOM_CLIPBOARD_HELPER"];
        if (helper) environment[@"DYLD_INSERT_LIBRARIES"] = helper;
        task.environment = environment;
        task.arguments = @[[NSString stringWithUTF8String:argv[2]], windows, @"--bridge"];
        task.standardOutput = NSFileHandle.fileHandleWithNullDevice;
        task.standardError = NSFileHandle.fileHandleWithNullDevice;
        NSError *error = nil;
        if (![task launchAndReturnError:&error]) return 4;
        NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:40];
        NSString *ready = [result stringByAppendingString:@".windows-ready"];
        while (![NSFileManager.defaultManager fileExistsAtPath:ready] && task.running && deadline.timeIntervalSinceNow > 0)
            [NSThread sleepForTimeInterval:0.02];
        NSString *received = [board stringForType:NSPasteboardTypeString];
        BOOL fromWindows = [[received stringByReplacingOccurrencesOfString:@"\r" withString:@""] isEqual:@"Blockintosh café 日本語\nLine two"];
        NSDate *clipboardDeadline = [NSDate dateWithTimeIntervalSinceNow:5];
        while (!fromWindows && task.running && clipboardDeadline.timeIntervalSinceNow > 0) {
            [NSThread sleepForTimeInterval:0.02];
            received = [board stringForType:NSPasteboardTypeString];
            fromWindows = [[received stringByReplacingOccurrencesOfString:@"\r" withString:@""] isEqual:@"Blockintosh café 日本語\nLine two"];
        }
        [board clearContents];
        [board setString:@"Mac to Wine café 日本語\nLine two" forType:NSPasteboardTypeString];
        NSInteger ownChange = board.changeCount;
        [NSData.data writeToFile:[result stringByAppendingString:@".host-ready"] atomically:YES];
        while (task.running && deadline.timeIntervalSinceNow > 0) [NSThread sleepForTimeInterval:0.02];
        if (task.running) [task terminate];
        [task waitUntilExit];
        if (board.changeCount == ownChange) { [board clearContents]; if (saved.count) [board writeObjects:saved]; }
        BOOL passed = fromWindows && task.terminationStatus == 0;
        printf("{\"windowsToMac\":%s,\"macToWindows\":%s,\"returncode\":%d}\n",
            fromWindows ? "true" : "false", task.terminationStatus == 0 ? "true" : "false", task.terminationStatus);
        return passed ? 0 : 1;
    }
}
