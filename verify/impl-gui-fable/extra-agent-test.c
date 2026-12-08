
/* ---- added by the verifier (verify-impl-gui-fable), not part of the commit ---- */
static void test_extra(void)
{
    const char *name = "VERIFY-EXTRA: references, dump in flight, mixed order";
    int ok = 1;
    PixmapPtr p, q[6];
    struct xf86_qubes_pixmap *priv;

    /* backing pixmap with two references: grant pages live until the last one */
    memset(&st, 0, sizeof(st));
    p = test_screen.CreatePixmap(&test_screen, 100, 100, 24,
                                 CREATE_PIXMAP_USAGE_BACKING_PIXMAP);
    p->refcnt++;
    test_screen.DestroyPixmap(p);
    CHECK(st.unshare_calls == 0 && st.live_pages == 10,
          "backing pixmap unshared while referenced (%d, %ld)",
          st.unshare_calls, st.live_pages);
    memset(p->devPrivate.ptr, 1, (size_t)p->devKind * 100);
    test_screen.DestroyPixmap(p);
    CHECK(st.unshare_calls == 1 && st.live_pages == 0 &&
          st.fb_create == st.fb_destroy, "backing pixmap not freed exactly once");

    /* plain pixmap with two references */
    memset(&st, 0, sizeof(st));
    p = test_screen.CreatePixmap(&test_screen, 100, 100, 24, 0);
    p->refcnt++;
    test_screen.DestroyPixmap(p);
    memset(p->devPrivate.ptr, 1, (size_t)p->devKind * 100);
    test_screen.DestroyPixmap(p);
    CHECK(st.share_calls == 0 && st.unshare_calls == 0 &&
          st.fb_create == st.fb_destroy, "plain pixmap: %d share, %d unshare",
          st.share_calls, st.unshare_calls);

    /* window dump in flight: the grant pages outlive the pixmap until the ACK */
    memset(&st, 0, sizeof(st));
    test_dummy.queue.next = test_dummy.queue.prev = &test_dummy.queue;
    p = test_screen.CreatePixmap(&test_screen, 64, 64, 24,
                                 CREATE_PIXMAP_USAGE_BACKING_PIXMAP);
    priv = xf86_qubes_pixmap_get_private(p);
    xf86_qubes_pixmap_add_to_list(priv);
    test_screen.DestroyPixmap(p);
    CHECK(st.unshare_calls == 0 && st.live_pages == 4 &&
          st.fb_create == st.fb_destroy, "pages released before the ACK");
    xf86_qubes_pixmap_remove_list_head();
    CHECK(st.unshare_calls == 1 && st.live_pages == 0, "pages not released by the ACK");

    /* mixed kinds, destroyed in another order; hooks stay installed */
    memset(&st, 0, sizeof(st));
    for (int i = 0; i < 6; i++)
        q[i] = test_screen.CreatePixmap(&test_screen, 40 + i, 30, 24,
                                        i % 2 ? CREATE_PIXMAP_USAGE_BACKING_PIXMAP : 0);
    CHECK(st.share_calls == 3, "%d share calls for 3 backing pixmaps", st.share_calls);
    for (int i = 0; i < 6; i++) {
        int k = (i * 5 + 3) % 6;
        CHECK((xf86_qubes_pixmap_get_private(q[k]) != NULL) == (k % 2),
              "pixmap %d has the wrong kind of memory", k);
        memset(q[k]->devPrivate.ptr, 2, (size_t)q[k]->devKind * 30);
        test_screen.DestroyPixmap(q[k]);
    }
    CHECK(st.unshare_calls == 3 && st.live_pages == 0 &&
          st.fb_create == st.fb_destroy, "mixed pixmaps not all freed");
    CHECK(test_screen.DestroyPixmap == qubes_destroy_pixmap &&
          test_dummy.DestroyPixmap == fbDestroyPixmap, "DestroyPixmap hooks changed");
    if (ok)
        printf("ok: %s\n", name);
}
