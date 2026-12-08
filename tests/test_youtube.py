from app.platforms.youtube import new_comments


def thread(id_, text, author):
    return {"id": id_, "snippet": {"topLevelComment": {"snippet": {
        "textOriginal": text, "authorChannelId": {"value": author}}}}}


def test_new_comments_skips_seen_and_own():
    items = [thread("c3", "uchinchi", "UC_me"), thread("c2", "ikkinchi", "UC_x"), thread("c1", "birinchi", "UC_y")]
    seen = {"c1"}
    msgs = new_comments(items, seen, channel_id="UC_me")
    assert [(m.chat_id, m.text, m.kind) for m in msgs] == [("c2", "ikkinchi", "comment")]
    assert seen == {"c1", "c2", "c3"}
