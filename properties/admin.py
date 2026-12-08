
from django.contrib import admin, messages
from django.utils import timezone

from .models import (
    Amenity,
    Property,
    PropertyImage,
    Booking,
    Application,
    Review,
    Favorite,
    Payment,
)


class PropertyImageInline(admin.TabularInline):
    model = PropertyImage
    extra = 1
    fields = ('image', 'is_featured')


@admin.register(Amenity)
class AmenityAdmin(admin.ModelAdmin):
    list_display = ('name', 'icon')
    search_fields = ('name',)


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'category',
        'county',
        'town',
        'monthly_rent',
        'status',
        'created_by',
        'date_posted',
    )
    list_filter = ('status', 'category', 'county')
    search_fields = ('title', 'description', 'town', 'estate', 'county')
    list_editable = ('status',)
    ordering = ('-date_posted',)
    readonly_fields = ('date_posted',)
    inlines = [PropertyImageInline]
    filter_horizontal = ('amenities',)

    fieldsets = (
        ('Basic Information', {
            'fields': (
                'title',
                'description',
                'category',
                'property_type',
                'status',
                'created_by',
            )
        }),
        ('Pricing', {
            'fields': (
                'monthly_rent',
                'deposit',
                'service_charge',
            )
        }),
        ('Property Details', {
            'fields': (
                'bedrooms',
                'bathrooms',
                'square_footage',
                'floor_number',
            )
        }),
        ('Location', {
            'fields': (
                'county',
                'town',
                'estate',
                'address',
                'latitude',
                'longitude',
            )
        }),
        ('Extras', {
            'fields': (
                'amenities',
                'video_url',
                'house_rules',
            ),
            'classes': ('collapse',)
        }),
        ('Nearby Places', {
            'fields': (
                'nearby_schools',
                'nearby_hospitals',
                'nearby_shopping',
                'nearby_bus_stops',
            ),
            'classes': ('collapse',)
        }),
    )


@admin.register(PropertyImage)
class PropertyImageAdmin(admin.ModelAdmin):
    list_display = ('property', 'is_featured')
    list_filter = ('is_featured',)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        'tenant',
        'property',
        'date',
        'time',
        'status',
        'created_at',
    )
    list_filter = ('status', 'date')
    search_fields = ('tenant__username', 'property__title')
    list_editable = ('status',)
    ordering = ('-created_at',)


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = (
        'tenant',
        'property',
        'status',
        'created_at',
    )
    list_filter = ('status',)
    search_fields = ('tenant__username', 'property__title')
    list_editable = ('status',)
    ordering = ('-created_at',)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('tenant', 'property', 'rating', 'date')
    list_filter = ('rating',)
    search_fields = ('tenant__username', 'property__title', 'text')
    ordering = ('-date',)


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ('user', 'property', 'created_at')
    search_fields = ('user__username', 'property__title')
    ordering = ('-created_at',)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):

    list_display = (
        'user',
        'payment_method',
        'till_number',
        'amount',
        'mpesa_code',
        'payment_type',
        'status',
        'reviewed_by',
        'created_at',
    )

    list_filter = (
        'payment_method',
        'status',
        'payment_type',
        'till_number',
        'created_at',
    )

    search_fields = (
        'user__username',
        'phone_number',
        'mpesa_code',
        'till_number',
        'external_reference',
    )

    readonly_fields = (
        'created_at',
        'receipt_preview',
        'reviewed_by',
        'reviewed_at',
    )

    ordering = ('-created_at',)

    actions = (
        'approve_manual_payments',
        'reject_manual_payments',
    )

    fieldsets = (
        ('Payment Information', {
            'fields': (
                'user',
                'property',
                'payment_method',
                'payment_type',
                'amount',
                'phone_number',
                'till_number',
                'status',
                'mpesa_code',
            )
        }),
        ('Payment Receipt', {
            'fields': (
                'receipt_image',
                'receipt_preview',
            )
        }),
        ('PayHero Tracking', {
            'fields': (
                'external_reference',
                'payhero_reference',
                'checkout_request_id',
            ),
            'classes': ('collapse',)
        }),
        ('Admin Verification', {
            'fields': (
                'reviewed_by',
                'reviewed_at',
                'admin_note',
            )
        }),
        ('Record Information', {
            'fields': ('created_at',)
        }),
    )

    @admin.display(description='Receipt Preview')
    def receipt_preview(self, obj):
        if obj and obj.receipt_image:
            from django.utils.html import format_html

            return format_html(
                '<a href="{}" target="_blank">'
                '<img src="{}" width="180" '
                'style="border-radius:8px;max-height:220px;'
                'object-fit:contain;">'
                '</a>',
                obj.receipt_image.url,
                obj.receipt_image.url,
            )

        return "No receipt uploaded"

    @admin.action(description='Approve selected manual M-PESA payments')
    def approve_manual_payments(self, request, queryset):
        eligible = queryset.filter(
            payment_method='manual',
            status='pending_verification',
        )

        updated = eligible.update(
            status='completed',
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )

        skipped = queryset.count() - updated

        if updated:
            self.message_user(
                request,
                f"{updated} manual payment(s) approved successfully.",
                messages.SUCCESS,
            )

        if skipped:
            self.message_user(
                request,
                f"{skipped} payment(s) were skipped because they "
                "were not awaiting manual verification.",
                messages.WARNING,
            )

    @admin.action(description='Reject selected manual M-PESA payments')
    def reject_manual_payments(self, request, queryset):
        eligible = queryset.filter(
            payment_method='manual',
            status='pending_verification',
        )

        updated = eligible.update(
            status='rejected',
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )

        skipped = queryset.count() - updated

        if updated:
            self.message_user(
                request,
                f"{updated} manual payment(s) rejected.",
                messages.SUCCESS,
            )

        if skipped:
            self.message_user(
                request,
                f"{skipped} payment(s) were skipped because they "
                "were not awaiting manual verification.",
                messages.WARNING,
            )
