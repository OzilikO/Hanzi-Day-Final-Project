from django.contrib import admin

from .models import Practice, Review, SavedWord


@admin.register(SavedWord)
class SavedWordAdmin(admin.ModelAdmin):
    list_display = ("han", "pinyin", "english", "user", "category", "stage", "due")
    list_filter = ("category", "user")
    search_fields = ("han", "pinyin", "english")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("word", "rating", "created")


@admin.register(Practice)
class PracticeAdmin(admin.ModelAdmin):
    list_display = ("word", "kind", "score", "created")
    list_filter = ("kind",)
