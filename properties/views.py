
import os
import re
import json
import uuid
from decimal import Decimal, InvalidOperation

import requests

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import (
    Property,
    Amenity,
    PropertyImage,
    Booking,
    Application,
    Favorite,
    Review,
    Payment,
)
from users.models import CustomUser


def property_list(request):
    properties = Property.objects.filter(status='available')

    q = request.GET.get('q')
    if q:
        properties = properties.filter(
            Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(town__icontains=q)
            | Q(estate__icontains=q)
        )

    county = request.GET.get('county')
    if county:
        properties = properties.filter(county__iexact=county)

    town = request.GET.get('town')
    if town:
        properties = properties.filter(town__icontains=town)

    estate = request.GET.get('estate')
    if estate:
        properties = properties.filter(estate__icontains=estate)

    category = request.GET.get('category')
    if category:
        properties = properties.filter(category=category)

    min_price = request.GET.get('min_price')
    if min_price:
        properties = properties.filter(monthly_rent__gte=min_price)

    max_price = request.GET.get('max_price')
    if max_price:
        properties = properties.filter(monthly_rent__lte=max_price)

    bedrooms = request.GET.get('bedrooms')
    if bedrooms and bedrooms != 'any':
        properties = properties.filter(bedrooms=bedrooms)

    bathrooms = request.GET.get('bathrooms')
    if bathrooms and bathrooms != 'any':
        properties = properties.filter(bathrooms=bathrooms)

    selected_amenities = request.GET.getlist('amenities')
    for amenity_id in selected_amenities:
        properties = properties.filter(amenities__id=amenity_id)

    context = {
        'properties': properties.distinct(),
        'amenities': Amenity.objects.all(),
        'categories': Property.CATEGORY_CHOICES,
        'params': request.GET,
    }

    return render(request, 'properties/property_list.html', context)


def property_detail(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)

    is_favorite = False
    if request.user.is_authenticated:
        is_favorite = Favorite.objects.filter(
            user=request.user,
            property=property_obj
        ).exists()

    reviews = Review.objects.filter(property=property_obj)

    rating_avg = 0
    if reviews.exists():
        rating_avg = sum(
            review.rating for review in reviews
        ) / reviews.count()

    context = {
        'property': property_obj,
        'is_favorite': is_favorite,
        'reviews': reviews,
        'rating_avg': round(rating_avg, 1),
    }

    return render(request, 'properties/property_detail.html', context)


@login_required
def property_create(request):
    if request.user.role not in [
        CustomUser.ROLE_LANDLORD,
        CustomUser.ROLE_AGENT,
        CustomUser.ROLE_ADMIN,
    ]:
        messages.error(
            request,
            "Only landlords and agents can list properties."
        )
        return redirect('dashboard_redirect')

    if request.method == 'POST':
        title = request.POST.get('title')
        description = request.POST.get('description')
        category = request.POST.get('category')
        monthly_rent = request.POST.get('monthly_rent')
        deposit = request.POST.get('deposit')
        service_charge = request.POST.get('service_charge', 0.00)
        bedrooms = request.POST.get('bedrooms', 0)
        bathrooms = request.POST.get('bathrooms', 0)
        square_footage = request.POST.get('square_footage')
        floor_number = request.POST.get('floor_number', 0)
        county = request.POST.get('county')
        town = request.POST.get('town')
        estate = request.POST.get('estate')
        address = request.POST.get('address')
        video_url = request.POST.get('video_url', '')
        house_rules = request.POST.get('house_rules', '')
        nearby_schools = request.POST.get('nearby_schools', '')
        nearby_hospitals = request.POST.get('nearby_hospitals', '')
        nearby_shopping = request.POST.get('nearby_shopping', '')
        nearby_bus_stops = request.POST.get('nearby_bus_stops', '')

        latitude = request.POST.get('latitude') or -1.2921
        longitude = request.POST.get('longitude') or 36.8219

        property_obj = Property.objects.create(
            title=title,
            description=description,
            category=category,
            monthly_rent=monthly_rent,
            deposit=deposit,
            service_charge=service_charge,
            bedrooms=bedrooms,
            bathrooms=bathrooms,
            square_footage=square_footage if square_footage else None,
            floor_number=floor_number,
            county=county,
            town=town,
            estate=estate,
            address=address,
            video_url=video_url,
            house_rules=house_rules,
            nearby_schools=nearby_schools,
            nearby_hospitals=nearby_hospitals,
            nearby_shopping=nearby_shopping,
            nearby_bus_stops=nearby_bus_stops,
            latitude=latitude,
            longitude=longitude,
            created_by=request.user,
            status='pending',
        )

        amenity_ids = request.POST.getlist('amenities')
        property_obj.amenities.set(amenity_ids)

        images = request.FILES.getlist('images')

        for index, image in enumerate(images):
            PropertyImage.objects.create(
                property=property_obj,
                image=image,
                is_featured=(index == 0),
            )

        messages.success(
            request,
            "Property listed successfully! It will appear on search "
            "results after admin approval."
        )
        return redirect('landlord_dashboard')

    context = {
        'amenities': Amenity.objects.all(),
        'categories': Property.CATEGORY_CHOICES,
    }

    return render(request, 'properties/property_form.html', context)


@login_required
def property_update(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)

    if (
        property_obj.created_by != request.user
        and not request.user.is_superuser
    ):
        messages.error(
            request,
            "You are not authorized to edit this property."
        )
        return redirect('dashboard_redirect')

    if request.method == 'POST':
        property_obj.title = request.POST.get('title')
        property_obj.description = request.POST.get('description')
        property_obj.category = request.POST.get('category')
        property_obj.monthly_rent = request.POST.get('monthly_rent')
        property_obj.deposit = request.POST.get('deposit')
        property_obj.service_charge = request.POST.get(
            'service_charge',
            0.00
        )
        property_obj.bedrooms = request.POST.get('bedrooms', 0)
        property_obj.bathrooms = request.POST.get('bathrooms', 0)

        square_footage = request.POST.get('square_footage')
        property_obj.square_footage = (
            square_footage if square_footage else None
        )

        property_obj.floor_number = request.POST.get('floor_number', 0)
        property_obj.county = request.POST.get('county')
        property_obj.town = request.POST.get('town')
        property_obj.estate = request.POST.get('estate')
        property_obj.address = request.POST.get('address')
        property_obj.video_url = request.POST.get('video_url', '')
        property_obj.house_rules = request.POST.get('house_rules', '')
        property_obj.nearby_schools = request.POST.get(
            'nearby_schools', ''
        )
        property_obj.nearby_hospitals = request.POST.get(
            'nearby_hospitals', ''
        )
        property_obj.nearby_shopping = request.POST.get(
            'nearby_shopping', ''
        )
        property_obj.nearby_bus_stops = request.POST.get(
            'nearby_bus_stops', ''
        )

        status = request.POST.get('status')
        if status:
            property_obj.status = status

        property_obj.save()

        amenity_ids = request.POST.getlist('amenities')
        property_obj.amenities.set(amenity_ids)

        images = request.FILES.getlist('images')

        if images:
            has_featured_image = property_obj.images.filter(
                is_featured=True
            ).exists()

            for index, image in enumerate(images):
                PropertyImage.objects.create(
                    property=property_obj,
                    image=image,
                    is_featured=(
                        not has_featured_image and index == 0
                    ),
                )

        messages.success(
            request,
            "Property updated successfully."
        )
        return redirect('landlord_dashboard')

    context = {
        'property': property_obj,
        'amenities': Amenity.objects.all(),
        'categories': Property.CATEGORY_CHOICES,
    }

    return render(request, 'properties/property_form.html', context)


@login_required
def property_delete(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)

    if (
        property_obj.created_by != request.user
        and not request.user.is_superuser
    ):
        messages.error(
            request,
            "You are not authorized to delete this property."
        )
        return redirect('dashboard_redirect')

    if request.method == 'POST':
        property_obj.delete()
        messages.success(
            request,
            "Property deleted successfully."
        )
        return redirect('landlord_dashboard')

    return render(
        request,
        'properties/property_confirm_delete.html',
        {'property': property_obj}
    )


@login_required
def book_viewing(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)

    if request.method == 'POST':
        Booking.objects.create(
            tenant=request.user,
            property=property_obj,
            date=request.POST.get('date'),
            time=request.POST.get('time'),
            message=request.POST.get('message'),
        )

        messages.success(
            request,
            "Viewing booked successfully! Awaiting landlord confirmation."
        )
        return redirect('tenant_dashboard')

    return redirect('property_detail', pk=pk)


@login_required
def apply_rental(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)

    if request.method == 'POST':
        message = request.POST.get('message')

        already_applied = Application.objects.filter(
            tenant=request.user,
            property=property_obj
        ).exists()

        if already_applied:
            messages.warning(
                request,
                "You have already applied for this property."
            )
        else:
            Application.objects.create(
                tenant=request.user,
                property=property_obj,
                message=message,
            )

            messages.success(
                request,
                "Application submitted successfully! "
                "Landlord will review your application."
            )

        return redirect('tenant_dashboard')

    return redirect('property_detail', pk=pk)


@login_required
def toggle_favorite(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)

    favorite, created = Favorite.objects.get_or_create(
        user=request.user,
        property=property_obj
    )

    if not created:
        favorite.delete()
        messages.success(
            request,
            f"{property_obj.title} removed from favorites."
        )
    else:
        messages.success(
            request,
            f"{property_obj.title} added to favorites."
        )

    referer = request.META.get('HTTP_REFERER')
    if referer:
        return redirect(referer)

    return redirect('property_detail', pk=pk)


@login_required
def add_review(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)

    if request.method == 'POST':
        Review.objects.create(
            tenant=request.user,
            property=property_obj,
            rating=request.POST.get('rating'),
            text=request.POST.get('text'),
        )

        messages.success(
            request,
            "Review submitted successfully."
        )

    return redirect('property_detail', pk=pk)


@login_required
def approve_property(request, pk):
    if (
        not request.user.is_superuser
        and request.user.role != CustomUser.ROLE_ADMIN
    ):
        messages.error(request, "Unauthorized operation.")
        return redirect('dashboard_redirect')

    property_obj = get_object_or_404(Property, pk=pk)
    property_obj.status = 'available'
    property_obj.save()

    messages.success(
        request,
        f"Property '{property_obj.title}' approved successfully."
    )

    return redirect('admin_dashboard')


@login_required
def verify_user(request, pk):
    if (
        not request.user.is_superuser
        and request.user.role != CustomUser.ROLE_ADMIN
    ):
        messages.error(request, "Unauthorized operation.")
        return redirect('dashboard_redirect')

    user = get_object_or_404(CustomUser, pk=pk)
    user.is_verified = True
    user.save()

    messages.success(
        request,
        f"User '{user.username}' verified successfully."
    )

    return redirect('admin_dashboard')


@login_required
def manage_booking(request, pk, status):
    booking = get_object_or_404(Booking, pk=pk)

    if (
        booking.property.created_by != request.user
        and not request.user.is_superuser
    ):
        messages.error(request, "Unauthorized operation.")
        return redirect('dashboard_redirect')

    if status in ['confirmed', 'declined', 'cancelled']:
        booking.status = status
        booking.save()

        messages.success(
            request,
            f"Booking status updated to {status}."
        )

    return redirect('landlord_dashboard')


@login_required
def manage_application(request, pk, status):
    application = get_object_or_404(Application, pk=pk)

    if (
        application.property.created_by != request.user
        and not request.user.is_superuser
    ):
        messages.error(request, "Unauthorized operation.")
        return redirect('dashboard_redirect')

    if status in ['accepted', 'rejected']:
        application.status = status
        application.save()

        if status == 'accepted':
            application.property.status = 'occupied'
            application.property.save()

        messages.success(
            request,
            f"Application status updated to {status}."
        )

    return redirect('landlord_dashboard')


# ==========================================================
# PAYHERO PAYMENT INTEGRATION
# ==========================================================

def get_payhero_headers():
    token = os.environ.get('PAYHERO_BASIC_AUTH', '').strip()

    if not token:
        raise ValueError("PAYHERO_BASIC_AUTH is missing.")

    authorization = (
        token if token.lower().startswith('basic ')
        else f'Basic {token}'
    )

    return {
        'Authorization': authorization,
        'Content-Type': 'application/json',
    }


@login_required
def payment_checkout(request, pk=None):
    property_obj = None

    if pk:
        property_obj = get_object_or_404(Property, pk=pk)

    payment_type = request.GET.get('type', 'rent_deposit')

    if payment_type not in dict(Payment.PAYMENT_TYPES):
        payment_type = 'rent_deposit'

    amount = request.GET.get('amount')

    if not amount:
        if property_obj:
            amount = property_obj.monthly_rent
        elif payment_type == 'viewing_fee':
            amount = Decimal('500.00')
        elif payment_type == 'landlord_verification':
            amount = Decimal('1000.00')
        else:
            amount = Decimal('1000.00')

    if request.method == 'POST':
        phone_number = request.POST.get(
            'phone_number', ''
        ).strip()

        pay_type = request.POST.get(
            'payment_type', payment_type
        )

        pay_amount = request.POST.get('amount', amount)
        payment_method = request.POST.get(
            'payment_method', 'payhero'
        ).strip().lower()

        clean_phone = re.sub(r'\D', '', phone_number)

        if clean_phone.startswith('0'):
            clean_phone = '254' + clean_phone[1:]
        elif clean_phone.startswith('7') or clean_phone.startswith('1'):
            clean_phone = '254' + clean_phone

        if not re.fullmatch(r'254[17]\d{8}', clean_phone):
            messages.error(
                request,
                "Enter a valid Kenyan mobile number, e.g. 0719678760."
            )
            return redirect(request.get_full_path())

        if pay_type not in dict(Payment.PAYMENT_TYPES):
            messages.error(request, "Invalid payment type.")
            return redirect(request.get_full_path())

        if payment_method not in dict(Payment.PAYMENT_METHODS):
            messages.error(request, "Invalid payment method.")
            return redirect(request.get_full_path())

        try:
            pay_amount = Decimal(str(pay_amount))

            if (
                not pay_amount.is_finite()
                or pay_amount <= 0
                or pay_amount != pay_amount.to_integral_value()
            ):
                raise InvalidOperation

        except (InvalidOperation, TypeError, ValueError):
            messages.error(
                request,
                "Enter a valid whole-number payment amount."
            )
            return redirect(request.get_full_path())

        # --------------------------------------------------
        # MANUAL M-PESA PAYMENT SUBMISSION
        # --------------------------------------------------

        if payment_method == 'manual':
            mpesa_code = request.POST.get(
                'mpesa_code', ''
            ).strip().upper()

            receipt_image = request.FILES.get('receipt_image')

            if not mpesa_code:
                messages.error(
                    request,
                    "Enter your M-PESA transaction code."
                )
                return redirect(request.get_full_path())

            if not re.fullmatch(r'[A-Z0-9]{8,20}', mpesa_code):
                messages.error(
                    request,
                    "Enter a valid M-PESA transaction code."
                )
                return redirect(request.get_full_path())

            if Payment.objects.filter(
                mpesa_code__iexact=mpesa_code
            ).exclude(mpesa_code__isnull=True).exclude(
                mpesa_code=''
            ).exists():
                messages.error(
                    request,
                    "This M-PESA transaction code has already been submitted."
                )
                return redirect(request.get_full_path())

            if receipt_image:
                if receipt_image.size > 5 * 1024 * 1024:
                    messages.error(
                        request,
                        "Receipt image must not exceed 5 MB."
                    )
                    return redirect(request.get_full_path())

                if not receipt_image.content_type.startswith('image/'):
                    messages.error(
                        request,
                        "Upload a valid receipt image."
                    )
                    return redirect(request.get_full_path())

            Payment.objects.create(
                user=request.user,
                property=property_obj,
                amount=pay_amount,
                phone_number=clean_phone,
                mpesa_code=mpesa_code,
                payment_method='manual',
                receipt_image=receipt_image,
                external_reference=None,
                till_number='5927622',
                payment_type=pay_type,
                status='pending_verification',
            )

            messages.success(
                request,
                "Your manual M-PESA payment details have been submitted. "
                "Your payment is awaiting admin verification."
            )

            return redirect('my_payments')

        # --------------------------------------------------
        # PAYHERO STK PUSH
        # --------------------------------------------------

        basic_auth = os.environ.get('PAYHERO_BASIC_AUTH', '').strip()
        channel_id = os.environ.get('PAYHERO_CHANNEL_ID', '').strip()
        callback_url = os.environ.get('PAYHERO_CALLBACK_URL', '').strip()

        if not all([basic_auth, channel_id, callback_url]):
            messages.error(
                request,
                "Payment service is not fully configured. "
                "Please contact support."
            )
            return redirect(request.get_full_path())

        payment = None

        try:
            channel_id = int(channel_id)

            external_reference = (
                f"NL-{uuid.uuid4().hex[:20].upper()}"
            )

            payment = Payment.objects.create(
                user=request.user,
                property=property_obj,
                amount=pay_amount,
                phone_number=clean_phone,
                mpesa_code='',
                payment_method='payhero',
                external_reference=external_reference,
                till_number='5927622',
                payment_type=pay_type,
                status='pending',
            )

            payload = {
                'amount': int(pay_amount),
                'phone_number': clean_phone,
                'channel_id': channel_id,
                'provider': 'm-pesa',
                'external_reference': external_reference,
                'customer_name': (
                    request.user.get_full_name()
                    or request.user.username
                ),
                'callback_url': callback_url,
            }

            response = requests.post(
                'https://backend.payhero.co.ke/api/v2/payments',
                json=payload,
                headers=get_payhero_headers(),
                timeout=30,
            )

            response.raise_for_status()
            result = response.json()

            if not result.get('success'):
                payment.status = 'failed'
                payment.save(update_fields=['status'])

                messages.error(
                    request,
                    "PayHero could not initiate your payment. "
                    "Please try again."
                )
                return redirect('my_payments')

            payment.payhero_reference = result.get('reference')
            payment.checkout_request_id = result.get(
                'CheckoutRequestID'
            )

            payment.save(
                update_fields=[
                    'payhero_reference',
                    'checkout_request_id',
                ]
            )

            messages.success(
                request,
                "M-Pesa payment request sent successfully. "
                "Enter your M-Pesa PIN on your phone to complete payment."
            )

        except (
            requests.RequestException,
            ValueError,
            TypeError,
        ) as error:
            print("PayHero payment initiation error:", error)

            if payment is not None:
                payment.status = 'failed'
                payment.save(update_fields=['status'])

            messages.error(
                request,
                "We could not initiate your M-Pesa payment. "
                "Please try again later."
            )

        return redirect('my_payments')

    context = {
        'property': property_obj,
        'till_number': '5927622',
        'store_name': 'Cheremo NyumbaLink',
        'amount': amount,
        'payment_type': payment_type,
    }

    return render(
        request,
        'properties/payment_checkout.html',
        context
    )


@csrf_exempt
@require_POST
def payhero_callback(request):
    try:
        data = json.loads(request.body.decode('utf-8'))
        callback = data.get('response', {})

        external_reference = callback.get('ExternalReference')

        if not external_reference:
            return JsonResponse(
                {
                    'success': False,
                    'message': 'Missing external reference',
                },
                status=400
            )

        payment = Payment.objects.filter(
            external_reference=external_reference,
            payment_method='payhero'
        ).first()

        if not payment:
            return JsonResponse(
                {
                    'success': False,
                    'message': 'Payment not found',
                },
                status=404
            )

        if payment.status == 'completed':
            return JsonResponse({'success': True})

        if not payment.payhero_reference:
            return JsonResponse(
                {
                    'success': False,
                    'message': 'Payment reference is not yet available',
                },
                status=503
            )

        # Verify the transaction directly with PayHero.
        verification_response = requests.get(
            'https://backend.payhero.co.ke/api/v2/transaction-status',
            params={
                'reference': payment.payhero_reference,
            },
            headers=get_payhero_headers(),
            timeout=20,
        )

        verification_response.raise_for_status()
        verification = verification_response.json()

        verified_status = str(
            verification.get('status', '')
        ).upper()

        if verified_status == 'FAILED':
            payment.status = 'failed'
            payment.save(update_fields=['status'])

            return JsonResponse({'success': True})

        if verified_status != 'SUCCESS':
            return JsonResponse(
                {
                    'success': False,
                    'message': 'Payment is not yet verified',
                },
                status=503
            )

        # Confirm the callback amount matches the stored payment.
        callback_amount = Decimal(
            str(callback.get('Amount', '0'))
        )

        if callback_amount != payment.amount:
            return JsonResponse(
                {
                    'success': False,
                    'message': 'Payment amount mismatch',
                },
                status=400
            )

        # Confirm the callback itself reports a successful payment.
        result_code = callback.get('ResultCode')
        callback_status = str(
            callback.get('Status', '')
        ).lower()

        if str(result_code) != '0' or callback_status != 'success':
            return JsonResponse(
                {
                    'success': False,
                    'message': 'Callback does not report success',
                },
                status=400
            )

        payment.status = 'completed'

        receipt = callback.get('MpesaReceiptNumber')
        if receipt:
            payment.mpesa_code = str(receipt)[:20]

        payment.save(
            update_fields=[
                'status',
                'mpesa_code',
            ]
        )

        return JsonResponse({'success': True})

    except (
        ValueError,
        TypeError,
        KeyError,
        InvalidOperation,
        json.JSONDecodeError,
    ):
        return JsonResponse(
            {
                'success': False,
                'message': 'Invalid callback data',
            },
            status=400
        )

    except requests.RequestException as error:
        print("PayHero callback verification error:", error)

        return JsonResponse(
            {
                'success': False,
                'message': 'Payment verification unavailable',
            },
            status=503
        )


@login_required
def my_payments(request):
    payments = Payment.objects.filter(user=request.user)

    context = {
        'payments': payments,
    }

    return render(
        request,
        'properties/my_payments.html',
        context
    )
