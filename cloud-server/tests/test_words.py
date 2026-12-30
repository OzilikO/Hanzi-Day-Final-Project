import io

from PIL import Image

from learning.models import SavedWord

from .base import CUP, ApiTest, photo

APPLE = {"han": "苹果", "pinyin": "píngguǒ", "english": "apple", "category": "food"}


class WordTest(ApiTest):
    def setUp(self):
        super().setUp()
        self.client = self.signup("ozan")

    def test_save_and_list_words(self):
        response = self.client.post("/api/words", CUP)
        self.assertEqual(response.status_code, 201)
        self.client.post("/api/words", APPLE)
        words = self.client.get("/api/words").data
        self.assertEqual([w["han"] for w in words], ["苹果", "杯子"])  # newest first
        self.assertEqual((words[1]["stage"], words[1]["strength"]), ("new", 0))
        self.assertFalse(words[1]["has_photo"])

    def test_same_word_again_counts_up_and_keeps_the_schedule(self):
        word = self.client.post("/api/words", CUP).data
        self.client.post(f"/api/words/{word['id']}/review", {"rating": "easy"})
        response = self.client.post("/api/words", {**CUP, "english": "a cup"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["times_captured"], 2)
        self.assertEqual(response.data["english"], "a cup")
        self.assertEqual(response.data["stage"], "learning")
        self.assertEqual(SavedWord.objects.count(), 1)

    def test_bad_words_are_refused(self):
        for change in ({"han": "cup"}, {"han": ""}, {"han": "杯" * 17}, {"pinyin": ""}):
            with self.subTest(change=change):
                response = self.client.post("/api/words", {**CUP, **change})
                self.assertEqual(response.status_code, 400)
        self.assertEqual(SavedWord.objects.count(), 0)

    def test_photo_is_made_small_and_loses_its_location(self):
        exif = Image.Exif()
        exif[0x010F] = "Phone maker"
        exif.get_ifd(0x8825)[1] = "N"  # GPS
        word = self.client.post("/api/words", {**CUP, "photo": photo(exif=exif)}).data
        self.assertTrue(word["has_photo"])
        response = self.client.get(f"/api/words/{word['id']}/photo")
        self.assertEqual(response["Content-Type"], "image/jpeg")
        image = Image.open(io.BytesIO(b"".join(response.streaming_content)))
        self.assertEqual(image.size, (1024, 768))
        self.assertEqual(dict(image.getexif()), {})

    def test_new_photo_replaces_the_old_file(self):
        self.client.post("/api/words", {**CUP, "photo": photo()})
        old = SavedWord.objects.get().photo
        self.client.post("/api/words", {**CUP, "photo": photo()})
        new = SavedWord.objects.get().photo
        self.assertNotEqual(old.name, new.name)
        self.assertFalse(old.storage.exists(old.name))
        self.assertTrue(new.storage.exists(new.name))

    def test_not_a_photo(self):
        upload = io.BytesIO(b"this is text")
        upload.name = "photo.jpg"
        response = self.client.post("/api/words", {**CUP, "photo": upload})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(SavedWord.objects.count(), 0)

    def test_other_users_cannot_see_or_change_my_words(self):
        pk = self.client.post("/api/words", {**CUP, "photo": photo()}).data["id"]
        other = self.signup("teacher")
        self.assertEqual(other.get("/api/words").data, [])
        self.assertEqual(other.get("/api/reviews").data["total"], 0)
        self.assertEqual(other.get("/api/progress").data["total_words"], 0)
        for response in (
            other.get(f"/api/words/{pk}"),
            other.get(f"/api/words/{pk}/photo"),
            other.post(f"/api/words/{pk}/review", {"rating": "good"}),
            other.post(f"/api/words/{pk}/practices", {"kind": "writing", "score": 1}),
            other.delete(f"/api/words/{pk}"),
        ):
            self.assertEqual(response.status_code, 404)
        self.assertEqual(SavedWord.objects.count(), 1)
        # Both can have the same word.
        self.assertEqual(other.post("/api/words", CUP).status_code, 201)

    def test_delete_a_word_with_its_photo(self):
        pk = self.client.post("/api/words", {**CUP, "photo": photo()}).data["id"]
        saved = SavedWord.objects.get().photo
        self.assertEqual(self.client.delete(f"/api/words/{pk}").status_code, 204)
        self.assertFalse(saved.storage.exists(saved.name))

    def test_practice_results_are_kept_with_the_word(self):
        pk = self.client.post("/api/words", CUP).data["id"]
        details = [{"pinyin": "bēi", "status": "good"}]
        response = self.client.post(
            f"/api/words/{pk}/practices",
            {"kind": "pronunciation", "score": 78, "details": details},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        practice = self.client.get(f"/api/words/{pk}").data["practices"][0]
        self.assertEqual((practice["score"], practice["details"]), (78, details))
        for bad in ({"kind": "writing", "score": 101}, {"kind": "singing", "score": 5}):
            response = self.client.post(f"/api/words/{pk}/practices", bad)
            self.assertEqual(response.status_code, 400)
