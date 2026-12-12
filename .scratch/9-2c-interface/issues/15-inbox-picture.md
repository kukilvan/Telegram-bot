# 15: The post picture — a thumbnail in a folded item, the photo or the video frame under the text

Status: in review
Complexity: complex (a migration, the bot loading files beside its answers, a new route that serves private pictures)
Blocked by: 13, 14

Spec: `../spec-6-inbox.md`. Sections: 1 (the rows of 15), 3.1, 3.2, 8, 10, the part «Ticket 15» of 11, 12.

Mockup: `../mockups/inbox-chosen.html`, pictures 1–4, 7, 8.

Terms: `CONTEXT.md` («Входящие»). ADRs: 0005, 0007, 0010. Standards: rules 1, 3, 4, 7, 9, 10. The gotcha of `PROJECT_CONTEXT.md` about `/static` (open to anyone).

## What to do

1. **Migration 0022**: the table `inbox_pictures` (8.2).
2. **The bot**: `inbox_message.picture_of` (pure, 8.1); the load in a task of its own after `take_in`, never before an answer.
3. **The core**: `inbox_pictures.py` (new), `Tracker.keep_inbox_picture`, `Tracker.inbox_picture`, `InboxEntry.picture` (the sizes and `video`, never the content).
4. **The web**: the route `inbox_picture`; the thumbnail and the picture under the text (8.3).
5. **`style.css`**: the thumbnail, the picture, the «▶».
6. **Docs**: `CONTEXT.md` («Картинка поста»), docstrings and `tools\code_map.py`, «Not Python», `docs/tests-map.md`.

## Done when

- [x] A forwarded post with a photo or a video shows its picture folded and unfolded; an album shows one.
- [x] The bot answers as fast as before, also when the load fails.
- [x] A press on the frame of a video opens the post in Telegram.
- [x] The picture is refused without a sign-in and goes with its item.
- [x] `core.py` is within 470 lines.
- [x] The tests of spec 11 for this ticket pass; pyflakes is clean, the code map is rebuilt, the full suite is green.

## Tests to add

The part «Ticket 15» of spec section 11.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. In Telegram forward to the **test bot**, one after another, posts from a public channel: one with a photo, one with a video, one with several photos, and last any post with text. Answer none of them.
   - Each new post sends the one before it to «Входящие». The last one waits in the chat and is not in the tab: that is right.
2. Open «Входящие» on the phone: each of the three posts has a small picture at the left, the video with «▶» on it.
3. Unfold the post with the photo: the text, under it the whole photo.
4. Unfold the post with the video: a frame with «▶». Press it: Telegram opens this post.

Posts that were in «Входящие» before have no picture: that is right.

«Не так» looks like:
- a broken picture sign;
- the bot answering later than usual;
- the picture above the text;
- a cut-off photo.
