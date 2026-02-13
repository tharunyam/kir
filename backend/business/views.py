# views.py
from requests import api
from rest_framework.decorators import api_view, parser_classes
from rest_framework import status
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.views import APIView
from kirazee_app.models import BusinessType, BusinessFeature, Business, BusinessMapping, Registration, BusinessOwnerDetails, BusinessFinancial
from .serializers import (
    BusinessTypeSerializer, BusinessFeatureSerializer, 
    Businesssection1serializers, Businesssection2Serializer, 
    Businesssection3Serializer, BusinessFinancialDetailSerializer,
    MenuItemsSerializer, BOMSerializer, productItemsSerializer,
    FashionProductSerializer, FashionProductVariantSerializer, FashionProductWithVariantsSerializer,
    GroceriesCategorySerializer, CountryandStatesSerializer,
    )
from consumer.gro_serializers import (
    GroceriesProductsSerializer,
    GroceriesProductVariantsSerializer,
    GroceriesProductWithPricingSerializer,
)
from consumer.gro_models import (
    GroceriesProducts,
    GroceriesCategories,
    GroceriesProductVariants,
)
from .models import MenuItems, BOM, BillOfMaterialsLog, productItems, BusinessApplication, ApplicationStep, CountryandStates, FashionProduct, FashionProductVariant, UniversalCategory
import json
from .google_maps import parse_google_maps_url
from PIL import Image
from io import BytesIO
from django.core.files import File
from django.conf import settings
import os
import time
import csv
import io
from decimal import Decimal
from django.db import connection
from django.db.models import Q
from django.db import transaction
from consumer.gro_views import GroceriesBulkUploadView
from django.db.models import Count, Value
from django.db.models.functions import Coalesce
import datetime, json, traceback
from consumer.serializers import BusinessSerializer
from consumer.combine import calculate_business_rating
from rest_framework.pagination import PageNumberPagination
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

def compress_image(image_file):
        """Compress image to 75% quality"""
        if not image_file:
            return None
            
        img = Image.open(image_file)
        # Convert RGBA to RGB if necessary
        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')
            
        # Create a BytesIO object
        img_io = BytesIO()
        # Save image with 75% quality
        img.save(img_io, format='JPEG', quality=75, optimize=True)
        # Rewind buffer so subsequent reads write full content
        img_io.seek(0)
        # Create a new Django friendly File object
        new_image = File(img_io, name=image_file.name)
        return new_image

# Ensure DB stores names starting with 'media/' while physical storage remains under MEDIA_ROOT
def _prefix_media_if_needed(field_file):
    try:
        if not field_file:
            return
        name = str(field_file).replace('\\', '/').lstrip('/')
        if not name.startswith('media/'):
            field_file.name = f"media/{name}"
    except Exception:
        pass

@api_view(['PUT'])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def update_business_details(request):
    """
    Unified update endpoint for business owners after setup.
    Query params: userID
    Body: business_id and any combination of fields across sections 1, 2, and 3.
    Supports multipart for logo/banner along with JSON fields.
    """
    user_id = request.query_params.get('userID')
    business_id = request.data.get('business_id')

    if not user_id or not business_id:
        return Response({"error": "userID (query) and business_id (body) are required"}, status=status.HTTP_400_BAD_REQUEST)

    # Ownership and existence
    try:
        business = Business.objects.get(business_id=business_id)
    except Business.DoesNotExist:
        return Response({"error": "Business not found"}, status=status.HTTP_404_NOT_FOUND)

    if not BusinessMapping.objects.filter(user__user_id=user_id, business=business).exists():
        return Response({"error": "You don't have permission to edit this business"}, status=status.HTTP_403_FORBIDDEN)

    # Handle image compression if provided
    if 'logo' in request.FILES:
        request.FILES['logo'] = compress_image(request.FILES['logo'])
    if 'banner' in request.FILES:
        request.FILES['banner'] = compress_image(request.FILES['banner'])

    # SECTION 1 updates (basic/business details + images)
    section1_serializer = Businesssection1serializers(
        business,
        data=request.data,
        partial=True,
        context={"user_id": user_id, "request": request}
    )
    section1_data = None
    if section1_serializer.is_valid():
        # Save images explicitly if present
        if 'logo' in request.FILES:
            logo_file = request.FILES['logo']
            logo_dir = os.path.join(settings.MEDIA_ROOT, 'business_logos')
            os.makedirs(logo_dir, exist_ok=True)
            if business.logo:
                try:
                    old_logo_path = os.path.join(settings.MEDIA_ROOT, str(business.logo))
                    if os.path.exists(old_logo_path):
                        os.remove(old_logo_path)
                    business.logo.delete(save=False)
                except Exception:
                    pass
            logo_filename = f"logo_{business.business_id}_{int(time.time())}.jpg"
            business.logo.save(os.path.join('business_logos', logo_filename), request.FILES['logo'], save=False)
            _prefix_media_if_needed(business.logo)

        if 'banner' in request.FILES:
            banner_file = request.FILES['banner']
            banner_dir = os.path.join(settings.MEDIA_ROOT, 'business_banners')
            os.makedirs(banner_dir, exist_ok=True)
            if business.banner:
                try:
                    old_banner_path = os.path.join(settings.MEDIA_ROOT, str(business.banner))
                    if os.path.exists(old_banner_path):
                        os.remove(old_banner_path)
                    business.banner.delete(save=False)
                except Exception:
                    pass
            banner_filename = f"banner_{business.business_id}_{int(time.time())}.jpg"
            business.banner.save(os.path.join('business_banners', banner_filename), request.FILES['banner'], save=False)
            _prefix_media_if_needed(business.banner)

        updated_business = section1_serializer.save()
        section1_data = Businesssection1serializers(updated_business, context={"user_id": user_id, "request": request}).data
    else:
        return Response({"section1_errors": section1_serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    # SECTION 2 updates (address/contact/location)
    section2_serializer = Businesssection2Serializer(business, data=request.data, partial=True)
    section2_data = None
    if section2_serializer.is_valid():
        updated_business2 = section2_serializer.save()
        section2_data = section2_serializer.data
    else:
        return Response({"section2_errors": section2_serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    # SECTION 3 updates (financial)
    try:
        financial = BusinessFinancial.objects.get(business=business)
        section3_serializer = Businesssection3Serializer(financial, data=request.data, partial=True)
    except BusinessFinancial.DoesNotExist:
        payload = request.data.copy()
        payload['business_id'] = business_id
        section3_serializer = Businesssection3Serializer(data=payload)

    section3_data = None
    if section3_serializer.is_valid():
        updated_financial = section3_serializer.save()
        section3_data = BusinessFinancialDetailSerializer(updated_financial).data
    else:
        return Response({"section3_errors": section3_serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    return Response({
        "message": "Business details updated successfully",
        "business_id": business.business_id,
        "section1": section1_data,
        "section2": section2_data,
        "section3": section3_data
    }, status=status.HTTP_200_OK)

@api_view(['PUT'])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def owner_update_business_details(request):
    user_id = request.query_params.get('userID')
    business_id = request.data.get('business_id')
    if not user_id or not business_id:
        return Response({"error": "userID (query) and business_id (body) are required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        business = Business.objects.get(business_id=business_id)
    except Business.DoesNotExist:
        return Response({"error": "Business not found"}, status=status.HTTP_404_NOT_FOUND)

    if not BusinessMapping.objects.filter(user__user_id=user_id, business=business).exists():
        return Response({"error": "You don't have permission to edit this business"}, status=status.HTTP_403_FORBIDDEN)

    if 'logo' in request.FILES:
        request.FILES['logo'] = compress_image(request.FILES['logo'])
    if 'banner' in request.FILES:
        request.FILES['banner'] = compress_image(request.FILES['banner'])

    if 'logo' in request.FILES:
        logo_dir = os.path.join(settings.MEDIA_ROOT, 'business_logos')
        os.makedirs(logo_dir, exist_ok=True)
        if business.logo:
            try:
                old_logo_path = os.path.join(settings.MEDIA_ROOT, str(business.logo))
                if os.path.exists(old_logo_path):
                    os.remove(old_logo_path)
                business.logo.delete(save=False)
            except Exception:
                pass
        logo_filename = f"logo_{business.business_id}_{int(time.time())}.jpg"
        business.logo.save(os.path.join('business_logos', logo_filename), request.FILES['logo'], save=False)
        _prefix_media_if_needed(business.logo)

    if 'banner' in request.FILES:
        banner_dir = os.path.join(settings.MEDIA_ROOT, 'business_banners')
        os.makedirs(banner_dir, exist_ok=True)
        if business.banner:
            try:
                old_banner_path = os.path.join(settings.MEDIA_ROOT, str(business.banner))
                if os.path.exists(old_banner_path):
                    os.remove(old_banner_path)
                business.banner.delete(save=False)
            except Exception:
                pass
        banner_filename = f"banner_{business.business_id}_{int(time.time())}.jpg"
        business.banner.save(os.path.join('business_banners', banner_filename), request.FILES['banner'], save=False)
        _prefix_media_if_needed(business.banner)

    if request.data.get('logo') == 'null':
        if business.logo:
            business.logo.delete(save=False)
        business.logo = None

    if request.data.get('banner') == 'null':
        if business.banner:
            business.banner.delete(save=False)
        business.banner = None

    section1_fields = ['businessName', 'businessWhatsapp', 'description', 'business_hours']
    data1 = {k: request.data.get(k) for k in section1_fields if k in request.data}
    if data1:
        s1 = Businesssection1serializers(business, data=data1, partial=True, context={"user_id": user_id, "request": request})
        if not s1.is_valid():
            return Response({"errors": s1.errors}, status=status.HTTP_400_BAD_REQUEST)
        s1.save()

    section2_fields = ['location', 'address', 'landmark', 'city', 'state', 'pincode', 'contact_support', 'contact_mobile', 'website_url', 'latitude', 'longitude']
    data2 = {k: request.data.get(k) for k in section2_fields if k in request.data}
    if data2:
        s2 = Businesssection2Serializer(business, data=data2, partial=True)
        if not s2.is_valid():
            return Response({"errors": s2.errors}, status=status.HTTP_400_BAD_REQUEST)
        s2.save()

    if 'business_licence' in request.data:
        business.business_licence = request.data.get('business_licence')
    if 'gst_num' in request.data:
        business.gst_num = request.data.get('gst_num')

    status_value = None
    if 'status' in request.data:
        status_value = request.data.get('status')
    elif 'Status' in request.data:
        status_value = request.data.get('Status')
    if status_value is not None:
        if isinstance(status_value, str):
            business.status = status_value.lower() in ['1', 'true', 'yes', 'on']
        else:
            business.status = bool(status_value)

    business.save()

    return Response({
        "message": "Business details updated successfully",
        "business_id": business.business_id
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
def user_status(request):
    """
    Unified user status endpoint
    Query: userID
    Returns a directive for frontend navigation across ONBOARDING, BUSINESS_SETUP, PAYMENT, COMPLETE.
    """
    user_id = request.query_params.get('userID')
    if not user_id:
        return Response({"error": "userID is required"}, status=status.HTTP_400_BAD_REQUEST)

    # 1) Try to find existing business via mapping
    try:
        # Prefer mapping to ensure ownership
        mapping = BusinessMapping.objects.filter(user__user_id=user_id).select_related('business').order_by('-id').first()
    except Exception:
        mapping = None

    if mapping and mapping.business:
        business = mapping.business

        # Section completion
        section1_complete = bool(business.businessName and business.businessType)
        section2_complete = bool(business.address and business.city and business.state)
        # Financial exists -> section3 base complete
        financial_exists = BusinessFinancial.objects.filter(business=business).exists()
        section3_complete = bool(financial_exists)

        overall_complete = section1_complete and section2_complete and section3_complete

        # Determine resume step
        resume_step = 1
        if not section1_complete:
            resume_step = 1
        elif not section2_complete:
            resume_step = 2
        elif not section3_complete:
            resume_step = 3

        # Payment status (DB stores as boolean/int)
        payment_status = bool(getattr(business, 'paymentstatus', False))

        if payment_status:
            return Response({
                "stage": "COMPLETE",
                "status": "ACTIVE",
                "redirectTo": None,
                "context": {"business_id": business.business_id}
            })

        if section3_complete and not payment_status:
            return Response({
                "stage": "PAYMENT",
                "status": "PENDING_PAYMENT",
                "redirectTo": "/business/preview-and-pay",
                "context": {"business_id": business.business_id}
            })

        # Business setup incomplete
        return Response({
            "stage": "BUSINESS_SETUP",
            "status": "IN_PROGRESS",
            "redirectTo": f"/business-setup/step-{resume_step}",
            "context": {"business_id": business.business_id, "resumeAtStep": resume_step}
        })

    # 2) No business: check onboarding application state
    try:
        app = (BusinessApplication.objects
               .filter(user__user_id=user_id)
               .order_by('-created_at')
               .first())
    except Exception:
        app = None

    if not app:
        return Response({
            "stage": "ONBOARDING",
            "status": "NOT_STARTED",
            "redirectTo": "/onboarding-flow",
            "context": {"application_id": None, "resumeAtStep": 1}
        })

    # Determine first incomplete step from ApplicationStep
    steps = {s.step_number: s for s in ApplicationStep.objects.filter(application=app)}
    resume_step = 1
    for n in [1, 2, 3]:
        s = steps.get(n)
        if not (s and s.is_completed):
            resume_step = n
            break

    status_map = {
        'in_progress': ('ONBOARDING', 'IN_PROGRESS', '/onboarding-flow'),
        'submitted': ('ONBOARDING', 'PENDING_REVIEW', '/onboarding-status'),
        'pending_review': ('ONBOARDING', 'PENDING_REVIEW', '/onboarding-status'),
        'requires_changes': ('ONBOARDING', 'REQUIRES_CHANGES', '/onboarding-flow'),
        'rejected': ('ONBOARDING', 'REJECTED', '/onboarding-status'),
        'approved': ('BUSINESS_SETUP', 'NOT_STARTED', '/business-setup/step-1'),
    }

    phase, st, redirect = status_map.get(app.status, ('ONBOARDING', app.status.upper(), '/onboarding-flow'))

    payload = {
        "stage": phase,
        "status": st,
        "redirectTo": redirect,
        "context": {
            "application_id": app.application_id,
        }
    }

    if phase == 'ONBOARDING':
        payload["context"]["resumeAtStep"] = resume_step

    return Response(payload)

@api_view(['POST'])
def parse_address_from_maps(request):
    """
    Parse Google Maps URL and return address components
    """
    maps_url = request.data.get('maps_url')
    if not maps_url:
        return Response(
            {'error': 'maps_url is required'}, 
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        address_data = parse_google_maps_url(maps_url)
        
        if not address_data or 'error' in address_data:
            return Response(
                {'error': address_data.get('error', 'Could not parse the Google Maps URL')}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Ensure required fields are present
        response_data = {
            'address': address_data.get('address', ''),
            'city': address_data.get('city', ''),
            'state': address_data.get('state', ''),
            'pincode': address_data.get('pincode', ''),
            'country': address_data.get('country', 'India'),  # Default to India
            'latitude': address_data.get('latitude'),
            'longitude': address_data.get('longitude'),
            'formatted_address': address_data.get('formatted_address', '')
        }
        
        return Response(response_data)
        
    except Exception as e:
        return Response(
            {'error': f'An error occurred: {str(e)}'}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET'])  # Allow only GET requests
def fetchbusinessesTypes(request):
    if request.method == 'GET':
        business_types = BusinessType.objects.filter(status=True)
        serializer = BusinessTypeSerializer(business_types, many=True, context={'request': request})
        return Response(serializer.data)
    # Optional fallback for unsupported methods
    return Response({"error": "Method not allowed"}, status=405)

@api_view(['GET'])
def fetchbusinessFeatures(request):
    if request.method == 'GET':
        business_feature = BusinessFeature.objects.filter(status=True)
        serializer = BusinessFeatureSerializer(business_feature, many=True)
        return Response(serializer.data)
    return Response({"error": "Method not allowed"}, status=405)

@api_view(['POST', 'GET', 'PUT'])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def CreateBusinessAPIView(request):
    user_id = request.query_params.get("userID")
    
    if not user_id:
        return Response({"error": "userID is required"}, status=status.HTTP_400_BAD_REQUEST)
    
    def compress_image(image_file):
        """Compress image to 75% quality"""
        if not image_file:
            return None
            
        img = Image.open(image_file)
        # Convert RGBA to RGB if necessary
        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')
            
        # Create a BytesIO object
        img_io = BytesIO()
        # Save image with 75% quality
        img.save(img_io, format='JPEG', quality=75, optimize=True)
        # Rewind buffer so subsequent reads write full content
        img_io.seek(0)
        # Create a new Django friendly File object
        new_image = File(img_io, name=image_file.name)
        return new_image

    if request.method in ['POST', 'PUT']:
        # Compress images before passing to serializer
        if 'logo' in request.FILES:
            request.FILES['logo'] = compress_image(request.FILES['logo'])
        if 'banner' in request.FILES:
            request.FILES['banner'] = compress_image(request.FILES['banner'])

    # GET: Retrieve draft/existing business for user
    if request.method == 'GET':
        try:
            user = Registration.objects.get(user_id=user_id, status=True)
        except Registration.DoesNotExist:
            return Response({"error": "Invalid userID"}, status=status.HTTP_404_NOT_FOUND)
        
        user_businesses = Business.objects.filter(
            user_mappings__user__user_id=user_id
        ).order_by('-created_at')
        
        if user_businesses.exists():
            business = user_businesses.first()
            
            # Get business financial details if exists
            financial_details = None
            try:
                financial = BusinessFinancial.objects.get(business=business)
                financial_serializer = BusinessFinancialDetailSerializer(financial)
                financial_details = financial_serializer.data
            except BusinessFinancial.DoesNotExist:
                financial_details = None
            
            # Determine completion status
            section1_complete = bool(business.businessName and business.businessType)
            section2_complete = bool(business.address and business.city and business.state)
            section3_complete = bool(financial_details and business.paymentstatus)
            
            business_data = {
                # Basic Business Info (Section 1)
                'business_id': business.business_id,
                'businessName': business.businessName,
                'businessType': business.businessType,
                'businessCategory': business.businessCategory,
                'description': business.description,
                'business_hours': business.business_hours,
                'level': business.level,
                'master': business.master,
                'businessEmail': business.businessEmail,
                'businessNumber': business.businessNumber,
                'businessWhatsapp': business.businessWhatsapp,
                'logo': request.build_absolute_uri(business.logo.url) if business.logo else None,
                'banner': request.build_absolute_uri(business.banner.url) if business.banner else None,
                
                # Location Info (Section 2)
                'location': business.location,
                'address': business.address,
                'landmark': business.landmark,
                'city': business.city,
                'state': business.state,
                'pincode': business.pincode,
                'contact_support': business.contact_support,
                'contact_mobile': business.contact_mobile,
                'website_url': business.website_url,
                'business_features': business.business_features,
                'latitude': business.latitude,
                'longitude': business.longitude,
                
                # Financial Info (Section 3) - Moved to top level
                'owner_pan': financial_details.get('owner_pan') if financial_details else None,
                'gstin': financial_details.get('gstin') if financial_details else None,
                'ifsc_code': financial_details.get('ifsc_code') if financial_details else None,
                'account_number': financial_details.get('account_number') if financial_details else None,
                'razor_pay_key_id': financial_details.get('razor_pay_key_id') if financial_details else None,
                'razor_pay_key_code': financial_details.get('razor_pay_key_code') if financial_details else None,
                'razor_webhook_secret': financial_details.get('razor_webhook_secret') if financial_details else None,
                'fssai_certification_number': financial_details.get('fssai_certification_number') if financial_details else None,
                'payment_status': business.paymentstatus,
                
                # Status Info
                'completion_status': {
                    'section1_complete': section1_complete,
                    'section2_complete': section2_complete,
                    'section3_complete': section3_complete,
                    'overall_complete': section1_complete and section2_complete and section3_complete,
                },
                
                # Metadata
                'created_at': business.created_at,
                'updated_at': business.updated_at
            }
            
            return Response({
                'message': 'Business data retrieved successfully',
                'has_existing_business': True,
                'business_data': business_data
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                'message': 'No existing business found',
                'has_existing_business': False,
                'business_data': None
            }, status=status.HTTP_200_OK)
    
    # PUT: Update existing business (edit functionality)
    elif request.method == 'PUT':
        business_id = request.data.get("business_id")
        section = request.query_params.get("section")
        
        if not business_id or not section:
            return Response({"error": "business_id and section are required for updates"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            business = Business.objects.get(business_id=business_id)
            # Verify user owns this business
            if not BusinessMapping.objects.filter(user__user_id=user_id, business=business).exists():
                return Response({"error": "You don't have permission to edit this business"}, status=status.HTTP_403_FORBIDDEN)
        except Business.DoesNotExist:
            return Response({"error": "Business not found"}, status=status.HTTP_404_NOT_FOUND)
        
        # Update based on section
        if section == "1":
            # Handle logo update
            if 'logo' in request.FILES:
                logo_file = request.FILES['logo']
                # Create directory if it doesn't exist
                logo_dir = os.path.join(settings.MEDIA_ROOT, 'business_logos')
                os.makedirs(logo_dir, exist_ok=True)
                
                # Delete old logo if exists
                if business.logo:
                    try:
                        old_logo_path = os.path.join(settings.MEDIA_ROOT, str(business.logo))
                        if os.path.exists(old_logo_path):
                            os.remove(old_logo_path)
                        business.logo.delete(save=False)
                    except Exception as e:
                        print(f"Error deleting old logo: {e}")

                # Compress and save new logo
                compressed_logo = compress_image(logo_file)
                if compressed_logo:
                    # Set a unique filename
                    logo_filename = f"logo_{business_id}_{int(time.time())}.jpg"
                    business.logo.save(
                        os.path.join('business_logos', logo_filename),
                        compressed_logo,
                        save=False
                    )
                    _prefix_media_if_needed(business.logo)

            # Handle banner update
            if 'banner' in request.FILES:
                banner_file = request.FILES['banner']
                # Create directory if it doesn't exist
                banner_dir = os.path.join(settings.MEDIA_ROOT, 'business_banners')
                os.makedirs(banner_dir, exist_ok=True)
                
                # Delete old banner if exists
                if business.banner:
                    try:
                        old_banner_path = os.path.join(settings.MEDIA_ROOT, str(business.banner))
                        if os.path.exists(old_banner_path):
                            os.remove(old_banner_path)
                        business.banner.delete(save=False)
                    except Exception as e:
                        print(f"Error deleting old banner: {e}")

                # Compress and save new banner
                compressed_banner = compress_image(banner_file)
                if compressed_banner:
                    # Set a unique filename
                    banner_filename = f"banner_{business_id}_{int(time.time())}.jpg"
                    business.banner.save(
                        os.path.join('business_banners', banner_filename),
                        compressed_banner,
                        save=False
                    )
                    _prefix_media_if_needed(business.banner)

            # Handle explicit removal of images
            if request.data.get('logo') == 'null':
                if business.logo:
                    business.logo.delete(save=False)
                business.logo = None
                
            if request.data.get('banner') == 'null':
                if business.banner:
                    business.banner.delete(save=False)
                business.banner = None

            # Update other business details
            serializer = Businesssection1serializers(
                business, 
                data=request.data, 
                partial=True, 
                context={
                    "user_id": user_id, 
                    "request": request
                }
            )
            
            if serializer.is_valid():
                updated_business = serializer.save()
                return Response({
                    "message": "Business basic details updated successfully",
                    "business_id": updated_business.business_id,
                    "business_details": serializer.data
                }, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        elif section == "2":
            serializer = Businesssection2Serializer(business, data=request.data, partial=True)
            if serializer.is_valid():
                updated_business = serializer.save()
                return Response({
                    "message": "Business address & location updated successfully",
                    "business_id": updated_business.business_id,
                    "business_details": serializer.data
                }, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        elif section == "3":
            # Update financial details
            try:
                financial = BusinessFinancial.objects.get(business=business)
                serializer = Businesssection3Serializer(financial, data=request.data, partial=True)
            except BusinessFinancial.DoesNotExist:
                # Create new financial record if doesn't exist
                request.data['business_id'] = business_id
                serializer = Businesssection3Serializer(data=request.data)
            
            if serializer.is_valid():
                updated_financial = serializer.save()
                return Response({
                    "message": "Business financial details updated successfully",
                    "business_id": business_id,
                    "financial_details": serializer.data
                }, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        return Response({"error": "Invalid section"}, status=status.HTTP_400_BAD_REQUEST)
    
    # POST: Create new business (existing functionality)
    elif request.method == 'POST':
        section = request.query_params.get("section")
        
        if not section:
            return Response({"error": "section is required"}, status=status.HTTP_400_BAD_REQUEST)

        # SECTION 1
        if section == "1":
            try:
                user = Registration.objects.get(user_id=user_id, status=True)
            except Registration.DoesNotExist:
                return Response({"error": "Invalid userID"}, status=status.HTTP_400_BAD_REQUEST)
            
            # Check if user already has a business mapping
            try:
                business_mapping = BusinessMapping.objects.get(user=user)
                existing_business = business_mapping.business
                
                # Update existing business
                serializer = Businesssection1serializers(existing_business, data=request.data, partial=True, context={"user_id": user_id, "request": request})
                if serializer.is_valid():
                    business = serializer.save()

                    if 'logo' in request.FILES:
                        logo_file = request.FILES['logo']
                        logo_dir = os.path.join(settings.MEDIA_ROOT, 'business_logos')
                        os.makedirs(logo_dir, exist_ok=True)
                        if business.logo:
                            try:
                                old_logo_path = os.path.join(settings.MEDIA_ROOT, str(business.logo))
                                if os.path.exists(old_logo_path):
                                    os.remove(old_logo_path)
                                business.logo.delete(save=False)
                            except Exception:
                                pass
                        compressed_logo = compress_image(logo_file)
                        if compressed_logo:
                            logo_filename = f"logo_{business.business_id}_{int(time.time())}.jpg"
                            business.logo.save(
                                os.path.join('business_logos', logo_filename),
                                compressed_logo,
                                save=False
                            )
                            _prefix_media_if_needed(business.logo)

                    if 'banner' in request.FILES:
                        banner_file = request.FILES['banner']
                        banner_dir = os.path.join(settings.MEDIA_ROOT, 'business_banners')
                        os.makedirs(banner_dir, exist_ok=True)
                        if business.banner:
                            try:
                                old_banner_path = os.path.join(settings.MEDIA_ROOT, str(business.banner))
                                if os.path.exists(old_banner_path):
                                    os.remove(old_banner_path)
                                business.banner.delete(save=False)
                            except Exception:
                                pass
                        compressed_banner = compress_image(banner_file)
                        if compressed_banner:
                            banner_filename = f"banner_{business.business_id}_{int(time.time())}.jpg"
                            business.banner.save(
                                os.path.join('business_banners', banner_filename),
                                compressed_banner,
                                save=False
                            )
                            _prefix_media_if_needed(business.banner)

                    business.save()

                    response_serializer = Businesssection1serializers(business, context={"user_id": user_id, "request": request})
                    return Response(
                        {"message": "Business updated successfully", "business_id": business.business_id, "business_details": response_serializer.data},
                        status=status.HTTP_200_OK
                    )
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                
            except BusinessMapping.DoesNotExist:
                # No existing business mapping, create new business
                serializer = Businesssection1serializers(data=request.data, context={"user_id": user_id, "request": request})
                if serializer.is_valid():
                    business = serializer.save()

                    # Ensure BusinessMapping is created for new business
                    BusinessMapping.objects.get_or_create(
                        user=user,
                        defaults={'business': business}
                    )

                    # Handle logo upload
                    if 'logo' in request.FILES:
                        logo_file = request.FILES['logo']
                        logo_dir = os.path.join(settings.MEDIA_ROOT, 'business_logos')
                        os.makedirs(logo_dir, exist_ok=True)
                        if business.logo:
                            try:
                                old_logo_path = os.path.join(settings.MEDIA_ROOT, str(business.logo))
                                if os.path.exists(old_logo_path):
                                    os.remove(old_logo_path)
                                business.logo.delete(save=False)
                            except Exception:
                                pass
                        compressed_logo = compress_image(logo_file)
                        if compressed_logo:
                            logo_filename = f"logo_{business.business_id}_{int(time.time())}.jpg"
                            business.logo.save(
                                os.path.join('business_logos', logo_filename),
                                compressed_logo,
                                save=False
                            )

                    # Handle banner upload
                    if 'banner' in request.FILES:
                        banner_file = request.FILES['banner']
                        banner_dir = os.path.join(settings.MEDIA_ROOT, 'business_banners')
                        os.makedirs(banner_dir, exist_ok=True)
                        if business.banner:
                            try:
                                old_banner_path = os.path.join(settings.MEDIA_ROOT, str(business.banner))
                                if os.path.exists(old_banner_path):
                                    os.remove(old_banner_path)
                                business.banner.delete(save=False)
                            except Exception:
                                pass
                        compressed_banner = compress_image(banner_file)
                        if compressed_banner:
                            banner_filename = f"banner_{business.business_id}_{int(time.time())}.jpg"
                            business.banner.save(
                                os.path.join('business_banners', banner_filename),
                                compressed_banner,
                                save=False
                            )

                    business.save()

                    response_serializer = Businesssection1serializers(business, context={"user_id": user_id, "request": request})
                    return Response(
                        {"message": "Business created successfully", "business_id": business.business_id, "business_details": response_serializer.data},
                        status=status.HTTP_201_CREATED
                    )
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # SECTION 2
        if section == "2":
            business_id = request.data.get("business_id")
            if not business_id:
                return Response({"error": "business_id is required for section 2"}, status=status.HTTP_400_BAD_REQUEST)

            try:
                business = Business.objects.get(business_id=business_id, status=True)
            except Business.DoesNotExist:
                return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

            serializer = Businesssection2Serializer(business, data=request.data, partial=True)
            if serializer.is_valid():
                updated_business = serializer.save()
                return Response(
                    {"message": "Business address & location added successfully", "business_id": updated_business.business_id,
                    "business_details": serializer.data},
                    status=status.HTTP_200_OK
                )
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        # SECTION 3
        if section == "3":
            serializer = Businesssection3Serializer(data=request.data)  # request.data is already parsed dict
            if serializer.is_valid():
                financial = serializer.save()
                return Response(
                    {"message": "Business financial details added successfully", "business_id": financial.business_id,
                    "financial_details": serializer.data},
                    status=status.HTTP_201_CREATED
                )
            else:
                return Response(serializer.errors)

        return Response({"error": "Invalid section"}, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
def business_summary(request):
    user_id = request.query_params.get('userID')
    business_id = request.query_params.get('business_id') or request.query_params.get('businessId')

    if not user_id:
        return Response({"error": "userID is required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        Registration.objects.get(user_id=user_id, status=True)
    except Registration.DoesNotExist:
        return Response({"error": "Invalid userID"}, status=status.HTTP_404_NOT_FOUND)

    def serialize_business(business):
        try:
            financial = BusinessFinancial.objects.get(business=business)
            financial_details = BusinessFinancialDetailSerializer(financial).data
        except BusinessFinancial.DoesNotExist:
            financial_details = None

        section1_complete = bool(business.businessName and business.businessType)
        section2_complete = bool(business.address and business.city and business.state)
        section3_complete = bool(financial_details)

        return {
            'business_id': business.business_id,
            'businessName': business.businessName,
            'businessType': business.businessType,
            'businessCategory': business.businessCategory,
            'description': business.description,
            'business_hours': business.business_hours,
            'level': business.level,
            'master': business.master,
            'businessEmail': business.businessEmail,
            'businessNumber': business.businessNumber,
            'businessWhatsapp': business.businessWhatsapp,
            'logo': request.build_absolute_uri(business.logo.url) if business.logo else None,
            'banner': request.build_absolute_uri(business.banner.url) if business.banner else None,
            'location': business.location,
            'address': business.address,
            'landmark': business.landmark,
            'city': business.city,
            'state': business.state,
            'pincode': business.pincode,
            'contact_support': business.contact_support,
            'contact_mobile': business.contact_mobile,
            'website_url': business.website_url,
            'business_features': business.business_features,
            'latitude': business.latitude,
            'longitude': business.longitude,
            'owner_pan': financial_details.get('owner_pan') if financial_details else None,
            'gstin': financial_details.get('gstin') if financial_details else None,
            'ifsc_code': financial_details.get('ifsc_code') if financial_details else None,
            'account_number': financial_details.get('account_number') if financial_details else None,
            'razor_pay_key_id': financial_details.get('razor_pay_key_id') if financial_details else None,
            'razor_pay_key_code': financial_details.get('razor_pay_key_code') if financial_details else None,
            'razor_webhook_secret': financial_details.get('razor_webhook_secret') if financial_details else None,
            'fssai_certification_number': financial_details.get('fssai_certification_number') if financial_details else None,
            'payment_status': business.paymentstatus,
            'status': business.status,
            'completion_status': {
                'section1_complete': section1_complete,
                'section2_complete': section2_complete,
                'section3_complete': section3_complete,
                'overall_complete': section1_complete and section2_complete and section3_complete,
            },
            'created_at': business.created_at,
            'updated_at': business.updated_at
        }

    if business_id:
        try:
            business = Business.objects.get(business_id=business_id)
        except Business.DoesNotExist:
            return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

        # Check if user has BusinessMapping to this business
        has_mapping = BusinessMapping.objects.filter(user__user_id=user_id, business=business).exists()
        
        # Check if user is POS/KOT user for this business or its master
        is_pos_user = False
        with connection.cursor() as cursor:
            # Check if user is POS for the specific business_id
            cursor.execute(
                """
                SELECT role FROM business_role_management
                WHERE assigned_to = %s AND business_id = %s AND status = 1
                """,
                [user_id, business_id]
            )
            row = cursor.fetchone()
            if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                is_pos_user = True
            else:
                # Check if user is POS for a master business that has this business as a child
                cursor.execute(
                    """
                    SELECT brm.role, brm.business_id 
                    FROM business_role_management brm
                    INNER JOIN businesses b ON b.business_id = brm.business_id
                    WHERE brm.assigned_to = %s 
                      AND brm.status = 1 
                      AND b.level = 'master'
                      AND b.status = 1
                      AND EXISTS (
                          SELECT 1 FROM businesses child 
                          WHERE child.master = brm.business_id 
                          AND child.business_id = %s 
                          AND child.status = 1
                      )
                    """,
                    [user_id, business_id]
                )
                master_row = cursor.fetchone()
                if master_row and master_row[0] and master_row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                    is_pos_user = True
        
        # Allow access if user has BusinessMapping OR is POS user
        if not has_mapping and not is_pos_user:
            return Response({"error": "You don't have access to this business"}, status=status.HTTP_403_FORBIDDEN)

        return Response({
            'message': 'Business summary retrieved successfully',
            'business_data': serialize_business(business)
        }, status=status.HTTP_200_OK)

    businesses = Business.objects.filter(user_mappings__user__user_id=user_id).order_by('-created_at')
    if not businesses.exists():
        return Response({
            'message': 'No business found',
            'business_data': None,
            'businesses': []
        }, status=status.HTTP_200_OK)

    latest = businesses.first()
    return Response({
        'message': 'Business summary retrieved successfully',
        'business_data': serialize_business(latest),
        'businesses': [serialize_business(b) for b in businesses]
    }, status=status.HTTP_200_OK)

@api_view(['GET'])
def business_hierarchy(request):
    user_id = request.query_params.get('user_id') or request.query_params.get('userID')
    if not user_id:
        return Response({"error": "user_id is required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        Registration.objects.get(user_id=user_id, status=True)
    except Registration.DoesNotExist:
        return Response({"error": "Invalid user_id"}, status=status.HTTP_404_NOT_FOUND)

    mapping = (BusinessMapping.objects
               .filter(user__user_id=user_id, status=True)
               .select_related('business')
               .order_by('-id')
               .first())
    if not mapping or not mapping.business:
        return Response({"error": "No business mapped for this user"}, status=status.HTTP_404_NOT_FOUND)

    biz = mapping.business
    master_business = biz
    if getattr(biz, 'master', None):
        try:
            master_business = Business.objects.get(business_id=biz.master)
        except Business.DoesNotExist:
            master_business = biz

    sub_qs = Business.objects.filter(master=master_business.business_id).order_by('created_at')

    def serialize(b):
        return {
            'business_id': b.business_id,
            'businessName': b.businessName,
            'level': b.level,
            'master': b.master,
            'businessType': b.businessType,
            'businessCategory': b.businessCategory,
            'address': b.address,
            'city': b.city,
            'state': b.state,
            'pincode': b.pincode,
            'latitude': b.latitude,
            'longitude': b.longitude,
            'logo': request.build_absolute_uri(b.logo.url) if b.logo else None,
            'banner': request.build_absolute_uri(b.banner.url) if b.banner else None,
            'status': b.status,
            'created_at': b.created_at,
            'updated_at': b.updated_at,
        }

    return Response({
        'master_business': serialize(master_business),
        'sub_businesses': [serialize(s) for s in sub_qs],
        'total_sub_businesses': sub_qs.count()
    }, status=status.HTTP_200_OK)

@api_view(['PATCH'])
def toggle_business_status(request, business_id):
    user_id = request.query_params.get('user_id') or request.query_params.get('userID')
    if not user_id:
        return Response({"error": "user_id is required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        Registration.objects.get(user_id=user_id, status=True)
    except Registration.DoesNotExist:
        return Response({"error": "Invalid user_id"}, status=status.HTTP_404_NOT_FOUND)

    mapping = (BusinessMapping.objects
               .filter(user__user_id=user_id, status=True)
               .select_related('business')
               .order_by('-id')
               .first())
    if not mapping or not mapping.business:
        return Response({"error": "No business mapped for this user"}, status=status.HTTP_404_NOT_FOUND)

    try:
        target = Business.objects.get(business_id=business_id)
    except Business.DoesNotExist:
        return Response({"error": "Business not found"}, status=status.HTTP_404_NOT_FOUND)

    owner_master = mapping.business
    if getattr(owner_master, 'master', None):
        try:
            owner_master = Business.objects.get(business_id=owner_master.master)
        except Business.DoesNotExist:
            pass

    if not (target.business_id == owner_master.business_id or target.master == owner_master.business_id):
        return Response({"error": "You don't have permission to modify this business"}, status=status.HTTP_403_FORBIDDEN)

    desired = request.data.get('status', None)
    if desired is None:
        new_status = not bool(target.status)
    else:
        if isinstance(desired, str):
            new_status = desired.lower() in ['1', 'true', 'yes', 'on']
        else:
            new_status = bool(desired)

    is_master = (target.master in [None, '', 'null']) or (str(getattr(target, 'level', '')).lower() == 'master')

    affected_subs = 0
    with transaction.atomic():
        if is_master:
            Business.objects.filter(
                Q(business_id=target.business_id) | Q(master=target.business_id)
            ).update(status=new_status)
            affected_subs = Business.objects.filter(master=target.business_id).count()
        else:
            target.status = new_status
            target.save(update_fields=['status'])

    return Response({
        "message": "Status updated successfully",
        "business_id": target.business_id,
        "is_master": is_master,
        "status": new_status,
        "affected_sub_businesses": affected_subs
    }, status=status.HTTP_200_OK)

@api_view(['POST'])
def CreateMenuItemsAPIView(request):
    if request.method == 'POST':
        user_id = request.query_params.get("userID")
        business_id = request.query_params.get("business_id")

        if not user_id or not business_id:
            return Response({"error": "userID and business_id are required"}, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate user exists and is active
        try:
            user = Registration.objects.get(user_id=user_id, status=True)
        except Registration.DoesNotExist:
            return Response({"error": "Invalid userID"}, status=status.HTTP_404_NOT_FOUND)
        
        # Validate business exists and is active
        try:
            business = Business.objects.get(business_id=business_id, status=True)
        except Business.DoesNotExist:
            return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

        # Check if user is a POS/KOT counter user via business_role_management
        # First check for direct POS role for the business_id
        # Then check if user is POS for a master business that owns this business_id
        is_pos_user = False
        pos_master_business_id = None
        with connection.cursor() as cursor:
            # First check if user is POS for the specific business_id
            cursor.execute(
                """
                SELECT role, business_id FROM business_role_management
                WHERE assigned_to = %s 
                  AND business_id COLLATE utf8mb4_0900_ai_ci = CAST(%s AS CHAR) COLLATE utf8mb4_0900_ai_ci 
                  AND status = 1
                """,
                [user_id, business_id]
            )
            row = cursor.fetchone()
            if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                is_pos_user = True
            else:
                # Check if user is POS for a master business that has this business as a child
                cursor.execute(
                    """
                    SELECT brm.role, brm.business_id 
                    FROM business_role_management brm
                    INNER JOIN businesses b ON b.business_id COLLATE utf8mb4_0900_ai_ci = brm.business_id COLLATE utf8mb4_0900_ai_ci
                    WHERE brm.assigned_to = %s 
                      AND brm.status = 1 
                      AND b.level = 'master'
                      AND b.status = 1
                      AND EXISTS (
                          SELECT 1 FROM businesses child 
                          WHERE child.master COLLATE utf8mb4_0900_ai_ci = brm.business_id COLLATE utf8mb4_0900_ai_ci 
                          AND child.business_id COLLATE utf8mb4_0900_ai_ci = %s 
                          AND child.status = 1
                      )
                    """,
                    [user_id, business_id]
                )
                master_row = cursor.fetchone()
                if master_row and master_row[0] and master_row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                    is_pos_user = True
                    pos_master_business_id = master_row[1]

        try:
            user_mapping = BusinessMapping.objects.select_related('business').get(user__user_id=user_id, status=True)
        except BusinessMapping.DoesNotExist:
            # If POS user, allow access
            if is_pos_user:
                user_mapping = None  # Set to None to bypass mapping checks
            else:
                return Response({"error": "User does not have access to any business"}, status=status.HTTP_403_FORBIDDEN)

        level_val = (business.level or '').strip().lower()
        if 'master' in level_val:
            child_ids = list(Business.objects.filter(master=business.business_id, status=True).values_list('business_id', flat=True))
            allowed_business_ids = set([business.business_id] + child_ids)
        else:
            allowed_business_ids = {business.business_id}
            if business.master:
                allowed_business_ids.add(business.master)

        # Skip mapping check if POS user
        if not is_pos_user:
            if user_mapping.business.business_id not in allowed_business_ids:
                return Response({"error": "User does not have access to this business"}, status=status.HTTP_403_FORBIDDEN)

        # Determine target business for creating the menu item
        # For POS users with master access, we still create the item in the selected business (child)
        # For regular users, use the business mapping logic
        target_business = business
        if is_pos_user:
            # POS users can create items in the business_id they specify (which could be a child)
            # The item will be created in the child business, not the master
            target_business = business
        elif not is_pos_user and 'master' in level_val:
            if user_mapping and user_mapping.business.business_id != business.business_id and user_mapping.business.business_id in allowed_business_ids:
                target_business = user_mapping.business

        # Create menu item
        serializer = MenuItemsSerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            # Set the business_id for the menu item
            serializer.validated_data['business_id'] = target_business
            menu_item = serializer.save()
            return Response({
                "message": "Menu item created successfully",
                "item_id": menu_item.item_id,
                "business_id": target_business.business_id,
                "menu_item_details": serializer.data
            }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def bulk_upload_menu_items(request):
    """Bulk upload MenuItems for a business from a CSV file.

    Query params:
      - userID or user_id (required)
      - business_id (required)
      - dry_run (optional: true/false) -> validate only, do not create

    Body (multipart/form-data):
      - file: CSV file with header row. Required columns:
          item_name, selling_price
        Optional columns:
          sku, description, item_category, item_type, preparation_time,
          quantity, original_cost, gst, availability_timings,
          is_active, status
    """

    user_id = request.query_params.get('userID') or request.query_params.get('user_id')
    business_id = request.query_params.get('business_id')
    dry_run_param = request.query_params.get('dry_run') or request.data.get('dry_run')

    def _to_bool(val, default=False):
        if val is None:
            return default
        if isinstance(val, bool):
            return val
        s = str(val).strip().lower()
        if s in ('1', 'true', 'yes', 'y'):
            return True
        if s in ('0', 'false', 'no', 'n'):
            return False
        return default

    dry_run = _to_bool(dry_run_param, default=False)

    if not user_id or not business_id:
        return Response({"error": "userID/user_id and business_id are required"}, status=status.HTTP_400_BAD_REQUEST)

    # Validate user exists and is active
    try:
        user = Registration.objects.get(user_id=user_id, status=True)
    except Registration.DoesNotExist:
        return Response({"error": "Invalid user_id"}, status=status.HTTP_404_NOT_FOUND)

    # Validate business exists and is active
    try:
        business = Business.objects.get(business_id=business_id, status=True)
    except Business.DoesNotExist:
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

    # Check if user is a POS/KOT/counter user for this business
    is_pos_user = False
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT role FROM business_role_management
            WHERE assigned_to = %s AND business_id = %s AND status = 1
            """,
            [user_id, business_id]
        )
        row = cursor.fetchone()
        if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
            is_pos_user = True

    # For non-POS users, enforce BusinessMapping
    if not is_pos_user:
        if not BusinessMapping.objects.filter(user__user_id=user_id, business=business, status=True).exists():
            return Response({"error": "User does not have access to this business"}, status=status.HTTP_403_FORBIDDEN)

    upload = request.FILES.get('file') or request.FILES.get('csv') or request.FILES.get('data')
    if not upload:
        return Response({"error": "CSV file is required (field name 'file')"}, status=status.HTTP_400_BAD_REQUEST)

    # Read CSV with tolerant encoding handling
    try:
        raw = upload.read()
        if isinstance(raw, bytes):
            enc_candidates = ['utf-8-sig', 'utf-8', 'cp1252', 'latin1']
            text = None
            last_exc = None
            for enc in enc_candidates:
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError as ue:
                    last_exc = ue
            if text is None:
                return Response({
                    "error": "Failed to read CSV: could not decode file with supported encodings.",
                    "details": str(last_exc) if last_exc else "Unknown decode error",
                    "suggestion": "Save the CSV as UTF-8 (with BOM) or try exporting again from Excel."
                }, status=status.HTTP_400_BAD_REQUEST)
        else:
            text = str(raw)
        reader = csv.DictReader(io.StringIO(text))
    except Exception as e:
        return Response({"error": f"Failed to read CSV: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

    if not reader.fieldnames:
        return Response({"error": "CSV file must have a header row"}, status=status.HTTP_400_BAD_REQUEST)

    # Map headers case-insensitively
    field_map = {k.lower().strip(): k for k in reader.fieldnames}

    # Support common header synonyms
    synonyms = {
        'item_name': ['name', 'item', 'item name'],
        'selling_price': ['selling price', 'price'],
        'original_cost': ['original cost', 'mrp', 'cost_price'],
        'item_category': ['category', 'item category'],
        'item_type': ['type', 'item type'],
        'preparation_time': ['prep_time', 'preparation time'],
        'availability_timings': ['availability', 'availability timings'],
        'is_active': ['is active', 'active'],
        'size_label': ['size_label', 'size label', 'size', 'variant_size', 'variant size'],
    }
    for canonical, alts in synonyms.items():
        if canonical not in field_map:
            for alt in alts:
                key = alt.lower().strip()
                if key in field_map:
                    field_map[canonical] = field_map[key]
                    break

    required_fields = ['item_name', 'selling_price']
    missing = [rf for rf in required_fields if rf not in field_map]
    if missing:
        return Response({
            "error": "Missing required columns in CSV",
            "missing_columns": missing
        }, status=status.HTTP_400_BAD_REQUEST)

    def _get(row, col):
        key = field_map.get(col)
        return row.get(key) if key else None

    def _to_decimal(val, default=None):
        try:
            if val is None or str(val).strip() == '':
                return default
            return Decimal(str(val).strip())
        except Exception:
            return default

    def _to_int(val, default=None):
        try:
            if val is None or str(val).strip() == '':
                return default
            return int(float(str(val).strip()))
        except Exception:
            return default

    results = {
        'rows_processed': 0,
        'created': 0,
        'errors': []
    }

    for idx, row in enumerate(reader, start=2):  # 1-based + header
        results['rows_processed'] += 1

        item_name = (_get(row, 'item_name') or '').strip()
        selling_price_raw = _get(row, 'selling_price')

        if not item_name:
            results['errors'].append({'row': idx, 'error': 'item_name is required'})
            continue
        if selling_price_raw is None or str(selling_price_raw).strip() == '':
            results['errors'].append({'row': idx, 'error': 'selling_price is required'})
            continue

        selling_price = _to_decimal(selling_price_raw)
        if selling_price is None or selling_price <= 0:
            results['errors'].append({'row': idx, 'error': 'selling_price must be a positive number'})
            continue

        original_cost = _to_decimal(_get(row, 'original_cost'))
        gst_val = _to_decimal(row.get(field_map.get('gst')) if 'gst' in field_map else None)
        quantity = _to_int(row.get(field_map.get('quantity')) if 'quantity' in field_map else None)

        is_active_val = None
        status_val = None
        if 'is_active' in field_map:
            is_active_val = _to_bool(_get(row, 'is_active'), default=True)
        if 'status' in field_map:
            status_val = _to_bool(row.get(field_map.get('status')), default=True)

        availability_val = _get(row, 'availability_timings')

        payload = {
            'item_name': item_name,
            'sku': row.get(field_map.get('sku')) if 'sku' in field_map else None,
            'description': row.get(field_map.get('description')) if 'description' in field_map else None,
            'item_category': _get(row, 'item_category'),
            'item_type': _get(row, 'item_type'),
            'preparation_time': _get(row, 'preparation_time'),
            'quantity': quantity,
            'original_cost': original_cost,
            'gst': gst_val,
            'selling_price': selling_price,
            'size_label': _get(row, 'size_label'),
        }

        if availability_val is not None and str(availability_val).strip() != '':
            payload['availability_timings'] = str(availability_val)

        if is_active_val is not None:
            payload['is_active'] = is_active_val
        if status_val is not None:
            payload['status'] = status_val

        serializer = MenuItemsSerializer(data=payload, context={"request": request})
        if not serializer.is_valid():
            results['errors'].append({'row': idx, 'error': serializer.errors})
            continue

        if not dry_run:
            serializer.save(business_id=business)
        results['created'] += 1

    return Response({
        'business_id': business.business_id,
        'dry_run': dry_run,
        **results
    }, status=status.HTTP_200_OK)

@api_view(['PUT', 'PATCH', 'DELETE'])
def MenuItemsManagementAPIView(request, item_id):
    user_id = request.query_params.get("userID")
    business_id = request.query_params.get("business_id")
    menu_item = request.query_params.get("item_id")

    print(f"\n{'='*60}")
    print(f"[MenuItemsManagementAPIView] Received request:")
    print(f"  - userID: {request.query_params.get('userID')}")
    print(f"  - business_id: {business_id}")
    print(f"  - item_id: {item_id}")
    print(f"  - Method: {request.method}")
    print(f"{'='*60}\n")
    
    if not user_id or not business_id:
        return Response({"error": "userID and business_id are required"}, status=status.HTTP_400_BAD_REQUEST)
    
    # Validate user exists and is active
    try:
        user = Registration.objects.get(user_id=user_id, status=True)
        print(f"[MenuItemsManagementAPIView] Valid Registration found for user_id={user_id}")
    except Registration.DoesNotExist:
        print(f"[MenuItemsManagementAPIView] Invalid userID: {user_id}")
        return Response({"error": "Invalid userID"}, status=status.HTTP_404_NOT_FOUND)
    
    # Validate business exists and is active
    try:
        business = Business.objects.get(business_id=business_id, status=True)
        print(f"[MenuItemsManagementAPIView] Valid Business found: {business.businessName}, level={business.level}, master={business.master}")
    except Business.DoesNotExist:
        print(f"[MenuItemsManagementAPIView] Invalid business_id: {business_id}")
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

    # Check if user is a POS/KOT counter user via business_role_management
    is_pos_user = False
    pos_master_business_id = None
    with connection.cursor() as cursor:
        # First check if user is POS for the specific business_id
        cursor.execute(
            """
            SELECT role, business_id FROM business_role_management
            WHERE assigned_to = %s 
              AND business_id COLLATE utf8mb4_0900_ai_ci = CAST(%s AS CHAR) COLLATE utf8mb4_0900_ai_ci 
              AND status = 1
            """,
            [user_id, business_id]
        )
        row = cursor.fetchone()
        print(f"[MenuItemsManagementAPIView] Checking POS user: user_id={user_id}, business_id={business_id}, row={row}")
        if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
            is_pos_user = True
            print(f"[MenuItemsManagementAPIView] User is POS/KOT for business {business_id}, role={row[0]}")
        else:
            # Check if user is POS for a master business that has this business as a child
            cursor.execute(
                """
                SELECT brm.role, brm.business_id 
                FROM business_role_management brm
                INNER JOIN businesses b 
                    ON b.business_id COLLATE utf8mb4_0900_ai_ci = brm.business_id COLLATE utf8mb4_0900_ai_ci
                WHERE brm.assigned_to = %s 
                  AND brm.status = 1 
                  AND b.level = 'master'
                  AND b.status = 1
                  AND EXISTS (
                      SELECT 1 FROM businesses child 
                      WHERE child.master COLLATE utf8mb4_0900_ai_ci = brm.business_id COLLATE utf8mb4_0900_ai_ci
                        AND child.business_id COLLATE utf8mb4_0900_ai_ci = CONVERT(%s USING utf8mb4) COLLATE utf8mb4_0900_ai_ci
                        AND child.status = 1
                  )
                """,
                [user_id, business_id]
            )
            master_row = cursor.fetchone()
            if master_row and master_row[0] and master_row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                is_pos_user = True
                pos_master_business_id = master_row[1]
                print(f"[MenuItemsManagementAPIView] User is POS/KOT for master business {pos_master_business_id} (which has child {business_id}), role={master_row[0]}")
            else:
                print(f"[MenuItemsManagementAPIView] User is NOT POS/KOT")

    # Resolve user's mapping and allowed business group
    try:
        user_mapping = BusinessMapping.objects.select_related('business').get(user__user_id=user_id, status=True)
        print(f"[MenuItemsManagementAPIView] Found BusinessMapping for user_id={user_id}")
    except BusinessMapping.DoesNotExist:
        print(f"[MenuItemsManagementAPIView] No BusinessMapping found for user_id={user_id}, is_pos_user={is_pos_user}")
        # If POS user, allow access
        if is_pos_user:
            user_mapping = None  # Set to None to bypass mapping checks
            print(f"[MenuItemsManagementAPIView] Allowing access as POS user")
        else:
            print(f"[MenuItemsManagementAPIView] Denying access - no mapping and not POS user")
            return Response({"error": "User does not have access to any business"}, status=status.HTTP_403_FORBIDDEN)

    level_val = (business.level or '').strip().lower()
    if 'master' in level_val:
        child_ids = list(Business.objects.filter(master=business.business_id, status=True).values_list('business_id', flat=True))
        allowed_business_ids = set([business.business_id] + child_ids)
    else:
        allowed_business_ids = {business.business_id}
        if business.master:
            allowed_business_ids.add(business.master)

    # Skip mapping check if POS user
    if not is_pos_user:
        if user_mapping.business.business_id not in allowed_business_ids:
            return Response({"error": "User does not have access to this business"}, status=status.HTTP_403_FORBIDDEN)
    
    # Get the menu item within allowed scope
    try:
        if is_pos_user:
            # For POS users, determine the master business ID
            # If pos_master_business_id is set, user is POS for master and we're querying a child
            # Otherwise, check if the business we're querying is a master
            master_biz_id = pos_master_business_id
            if not master_biz_id and 'master' in level_val:
                master_biz_id = business.business_id
            
            if master_biz_id:
                # User is POS for master business (either directly or indirectly via child)
                # Search in master + all children
                child_ids = list(Business.objects.filter(master=master_biz_id, status=True).values_list('business_id', flat=True))
                pos_allowed_business_ids = set([master_biz_id] + child_ids)
                menu_item = MenuItems.objects.get(item_id=item_id, business_id__business_id__in=pos_allowed_business_ids)
                print(f"[MenuItemsManagementAPIView] POS user - searching in master + children: {pos_allowed_business_ids}")
            else:
                # For POS users, just get the item for the business (not a master business)
                menu_item = MenuItems.objects.get(item_id=item_id, business_id=business)
        elif 'master' in level_val and user_mapping and user_mapping.business.business_id == business.business_id:
            menu_item = MenuItems.objects.get(item_id=item_id, business_id__business_id__in=allowed_business_ids)
        else:
            target_business = business
            if 'master' in level_val and user_mapping and user_mapping.business.business_id in allowed_business_ids and user_mapping.business.business_id != business.business_id:
                target_business = user_mapping.business
            menu_item = MenuItems.objects.get(item_id=item_id, business_id=target_business)
    except MenuItems.DoesNotExist:
        return Response({"error": "Menu item not found"}, status=status.HTTP_404_NOT_FOUND)
    
    # Handle DELETE request
    if request.method == 'DELETE':
        item_name = menu_item.item_name
        menu_item.delete()
        return Response({
            "message": f"Menu item '{item_name}' deleted successfully",
            "item_id": item_id
        }, status=status.HTTP_200_OK)
    
    # Handle PUT and PATCH requests (UPDATE)
    if request.method in ['PUT', 'PATCH']:
        # Extract uploaded image file (if any) but do NOT send it through the serializer.
        # We'll attach it directly to the model after other fields are validated.
        uploaded_image = request.FILES.get('item_image')

        # Prepare data for serializer (exclude item_image entirely)
        data = request.data.copy()
        variant_source_data = data.copy()

        # Remove item_image from data in all cases so DRF doesn't try to re-validate it
        if 'item_image' in data:
            data.pop('item_image', None)
        
        # Parse JSON fields that might come as strings from FormData
        json_fields = ['availability_timings']
        for field in json_fields:
            if field in data and isinstance(data[field], str):
                try:
                    data[field] = json.loads(data[field])
                except (json.JSONDecodeError, ValueError, TypeError):
                    # If parsing fails, try to remove the field or keep as is
                    pass
        
        # Handle gst_percentage -> gst field mapping
        if 'gst_percentage' in data and 'gst' not in data:
            data['gst'] = data['gst_percentage']
        
        # Convert numeric fields if they come as strings
        numeric_fields = ['quantity', 'original_cost', 'gst', 'gst_percentage', 'selling_price']
        for field in numeric_fields:
            if field in data and isinstance(data[field], str):
                try:
                    # Handle empty strings
                    if data[field].strip() == '':
                        if field == 'quantity':
                            data[field] = 0
                        else:
                            data.pop(field, None)
                    else:
                        if field in ['gst', 'gst_percentage']:
                            data[field] = float(data[field])
                        else:
                            data[field] = Decimal(data[field])
                except (ValueError, TypeError):
                    pass
        
        # Handle boolean fields
        boolean_fields = ['status', 'is_active']
        for field in boolean_fields:
            if field in data:
                if isinstance(data[field], str):
                    data[field] = data[field].lower() in ('true', '1', 'yes')
                elif isinstance(data[field], int):
                    data[field] = bool(data[field])

        # Always treat updates as partial to avoid requiring all fields.
        serializer = MenuItemsSerializer(menu_item, data=data, partial=True, context={"request": request})

        if serializer.is_valid():
            updated_menu_item = serializer.save()

            # If a new image was uploaded, attach it directly to the model instance.
            if uploaded_image:
                updated_menu_item.item_image = uploaded_image
                updated_menu_item.save(update_fields=['item_image'])
            
            # Get the serialized data with the image URL
            response_serializer = MenuItemsSerializer(updated_menu_item, context={"request": request})
            
            return Response({
                "message": "Menu item updated successfully",
                "item_id": updated_menu_item.item_id,
                "menu_item_details": response_serializer.data
            }, status=status.HTTP_200_OK)
        
        print(f"[MenuItemsManagementAPIView] Validation Errors: {serializer.errors}")
        return Response({"error": "Validation failed", "details": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

@api_view(['POST'])
def addBOMItems(request):
    if request.method == 'POST':
        business_id = request.query_params.get("business_id")
        product_id = request.query_params.get("product_id")
        user_id = request.query_params.get("user_id")  # Add user_id for logging

        if not business_id or not product_id:
            return Response({"error": "business_id and product_id are required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            business = Business.objects.get(business_id=business_id, status=True)
        except Business.DoesNotExist:
            return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

        # Check if menu item exists
        try:
            menu_item = MenuItems.objects.get(item_id=product_id)
        except MenuItems.DoesNotExist:
            return Response({"error": f"Menu item with ID {product_id} does not exist"}, status=status.HTTP_404_NOT_FOUND)

        # Check if menu item belongs to the business
        try:
            item = MenuItems.objects.get(item_id=product_id, business_id=business, status=True)
        except MenuItems.DoesNotExist:
            return Response({
                "error": f"Menu item {product_id} doesn't belong to business {business_id}",
                "debug_info": {
                    "requested_business_id": business_id,
                    "menu_item_business_id": menu_item.business_id.business_id,
                    "menu_item_status": menu_item.status
                }
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = BOMSerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            from django.db import transaction, connection
            
            try:
                with transaction.atomic():
                    # Save the BOM item first with default status = 1
                    bom = serializer.save(business_id=business, product_id=item)
                    bom.status = 1  # Set default status as active
                    bom.save()
                    
                    # Create log entry after BOM is created (satisfies FK constraint)
                    new_data = {
                        'bom_id': bom.bom_id,
                        'business_id': str(bom.business_id.business_id),
                        'product_id': bom.product_id.item_id,
                        'ingredients': bom.ingredients,
                        'quantity': str(bom.quantity),
                        'unit': bom.unit,
                        'cost': str(bom.cost),
                        'status': bom.status,
                        'created_at': bom.created_at.isoformat() if bom.created_at else None,
                        'updated_at': bom.updated_at.isoformat() if bom.updated_at else None
                    }
                    
                    # Create log entry with user_id
                    BillOfMaterialsLog.objects.create(
                        bom_id=bom.bom_id,
                        user_id=int(user_id) if user_id else None,
                        action_type='INSERT',
                        old_data=None,
                        new_data=new_data
                    )
                    
            except Exception as e:
                return Response({
                    "error": f"Failed to create BOM item: {str(e)}"
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
            response_serializer = BOMSerializer(bom)
            return Response({
                "message": "BOM item added successfully",
                "bom_id": bom.bom_id,
                "bom_details": response_serializer.data
            }, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@api_view(['PUT', 'PATCH', 'DELETE'])
def BOMItemsManagementAPIView(request):
    user_id = request.query_params.get("user_id")
    business_id = request.query_params.get("business_id")
    bom_id = request.query_params.get("bom_id")

    if not user_id or not business_id or not bom_id:
        return Response({"error": "user_id, business_id and bom_id are required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        bom = BOM.objects.get(bom_id=bom_id, business_id=business_id, status=1)
    except BOM.DoesNotExist:
        # Check if BOM exists but is soft deleted
        try:
            soft_deleted_bom = BOM.objects.get(bom_id=bom_id, business_id=business_id, status=0)
            return Response({"error": "BOM item is already deleted"}, status=status.HTTP_410_GONE)
        except BOM.DoesNotExist:
            return Response({"error": "Invalid bom_id"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == 'PUT' or request.method == 'PATCH':
        from django.db import transaction
        
        try:
            with transaction.atomic():
                # Capture old data before update
                old_data = {
                    'bom_id': bom.bom_id,
                    'business_id': str(bom.business_id.business_id),
                    'product_id': bom.product_id.item_id,
                    'ingredients': bom.ingredients,
                    'quantity': str(bom.quantity),
                    'unit': bom.unit,
                    'cost': str(bom.cost),
                    'status': bom.status,
                    'created_at': bom.created_at.isoformat() if bom.created_at else None,
                    'updated_at': bom.updated_at.isoformat() if bom.updated_at else None
                }
                
                serializer = BOMSerializer(bom, data=request.data, partial=True)
                if serializer.is_valid():
                    updated_bom = serializer.save()
                    
                    # Capture new data after update
                    new_data = {
                        'bom_id': updated_bom.bom_id,
                        'business_id': str(updated_bom.business_id.business_id),
                        'product_id': updated_bom.product_id.item_id,
                        'ingredients': updated_bom.ingredients,
                        'quantity': str(updated_bom.quantity),
                        'unit': updated_bom.unit,
                        'cost': str(updated_bom.cost),
                        'status': updated_bom.status,
                        'created_at': updated_bom.created_at.isoformat() if updated_bom.created_at else None,
                        'updated_at': updated_bom.updated_at.isoformat() if updated_bom.updated_at else None
                    }
                    
                    # Create log entry for update
                    BillOfMaterialsLog.objects.create(
                        bom_id=updated_bom.bom_id,
                        user_id=int(user_id),
                        action_type='UPDATE',
                        old_data=old_data,
                        new_data=new_data
                    )
                    
                    return Response({
                        "message": "BOM item updated successfully",
                        "bom_id": updated_bom.bom_id,
                        "bom_details": serializer.data
                    }, status=status.HTTP_200_OK)
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                
        except Exception as e:
            return Response({
                "error": f"Failed to update BOM item: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    elif request.method == 'DELETE':
        from django.db import transaction
        
        try:
            with transaction.atomic():
                # Prepare old_data for logging (before soft delete)
                old_data = {
                    'bom_id': bom.bom_id,
                    'business_id': str(bom.business_id.business_id),
                    'product_id': bom.product_id.item_id,
                    'ingredients': bom.ingredients,
                    'quantity': str(bom.quantity),
                    'unit': bom.unit,
                    'cost': str(bom.cost),
                    'status': bom.status,
                    'created_at': bom.created_at.isoformat() if bom.created_at else None,
                    'updated_at': bom.updated_at.isoformat() if bom.updated_at else None
                }
                
                # Perform soft delete by setting status = 0
                bom.status = 0
                bom.save()
                
                # Prepare new_data after soft delete
                new_data = {
                    'bom_id': bom.bom_id,
                    'business_id': str(bom.business_id.business_id),
                    'product_id': bom.product_id.item_id,
                    'ingredients': bom.ingredients,
                    'quantity': str(bom.quantity),
                    'unit': bom.unit,
                    'cost': str(bom.cost),
                    'status': bom.status,  # Now 0 (soft deleted)
                    'created_at': bom.created_at.isoformat() if bom.created_at else None,
                    'updated_at': bom.updated_at.isoformat() if bom.updated_at else None
                }
                
                # Create log entry for soft delete
                BillOfMaterialsLog.objects.create(
                    bom_id=bom.bom_id,
                    user_id=int(user_id),
                    action_type='DELETE',
                    old_data=old_data,
                    new_data=new_data
                )
                
        except Exception as e:
            return Response({
                "error": f"Failed to delete BOM item: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        return Response({
            "message": "BOM item deleted successfully (soft delete)",
            "bom_id": bom_id,
            "status": "inactive"
        }, status=status.HTTP_200_OK)

@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def addProductItems(request):
    if request.method == 'POST':
        user_id = request.query_params.get("user_id")
        business_id = request.query_params.get("business_id")

        if not user_id or not business_id:
            return Response({"error": "user_id and business_id are required"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            user = Registration.objects.get(user_id=user_id, status=True)
        except Registration.DoesNotExist:
            return Response({"error": "Invalid user_id"}, status=status.HTTP_404_NOT_FOUND)
        
        try:
            business = Business.objects.get(business_id=business_id, status=True)
        except Business.DoesNotExist:
            return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)
        
        # Check if user is a POS/KOT counter user via business_role_management
        is_pos_user = False
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT role FROM business_role_management
                WHERE assigned_to = %s AND business_id = %s AND status = 1
                """,
                [user_id, business_id]
            )
            row = cursor.fetchone()
            if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                is_pos_user = True
        
        # Check user access: direct mapping OR access via master business
        if not is_pos_user:
            # Get user's business mapping
            user_mapping = BusinessMapping.objects.filter(user__user_id=user_id, status=True).select_related('business').first()
            
            if not user_mapping:
                return Response({"error": "User does not have access to any business"}, status=status.HTTP_403_FORBIDDEN)
            
            # Get the user's mapped business
            user_business = user_mapping.business
            
            # Determine if user has access to the requested business
            # User has access if:
            # 1. Direct mapping to the requested business
            # 2. Mapped to master business and requesting a child business
            # 3. Mapped to a child business and requesting the master
            
            has_access = False
            
            # Check if user's business matches the requested business
            if user_business.business_id == business_id:
                has_access = True
            # Check if user's business is the master of the requested business
            elif business.master and user_business.business_id == business.master:
                has_access = True
            # Check if requested business is the master of user's business
            elif user_business.master and user_business.master == business_id:
                has_access = True
            
            if not has_access:
                return Response({"error": "User does not have access to this business"}, status=status.HTTP_403_FORBIDDEN)

        data = request.data.copy()

        bt = (business.businessType or '').strip().upper()
        is_grocery_business = bt == 'R01'
        is_fashion_business = bt == 'R08'

        if is_grocery_business:
            if 'is_visible' not in data or str(data.get('is_visible')).strip() == '':
                data['is_visible'] = 1
        else:
            data.pop('is_visible', None)
        
        if is_grocery_business and 'is_customizable' in data:
            v = data.get('is_customizable')
            if v in [None, '', 'null']:
                data.pop('is_customizable', None)
            elif isinstance(v, str):
                data['is_customizable'] = v.strip().lower() in ('1', 'true', 'yes', 'y')
            else:
                data['is_customizable'] = bool(v)

        if not is_grocery_business:
            data.pop('is_customizable', None)
        
        # Normalize category field name
        if 'category_id' in data and 'category' not in data:
            data['category'] = data.get('category_id')
        
        # Ensure category is present for grocery products; fallback gracefully
        if is_grocery_business and not data.get('category'):
            # Try derive from category_name or sub_category
            cat_name = data.get('category_name') or data.get('sub_category')
            cat_obj = None
            try:
                if cat_name:
                    cat_obj = GroceriesCategories.objects.filter(category_name__iexact=cat_name).first()
            except Exception:
                cat_obj = None
            if not cat_obj:
                # Use or create a default 'Uncategorized' category
                try:
                    cat_obj, _ = GroceriesCategories.objects.get_or_create(category_name='Uncategorized', defaults={'gst_rate': 0})
                except Exception:
                    cat_obj = GroceriesCategories.objects.order_by('category_id').first()
            if cat_obj:
                data['category'] = cat_obj.category_id

        # Assign business FK
        data['business_id'] = business.business_id

        # Handle image upload based on product type
        if is_grocery_business:
            # Grocery products use main_image (CharField)
            if 'main_image' in request.FILES:
                img_file = request.FILES['main_image']
                compressed = compress_image(img_file)
                if compressed:
                    os.makedirs(os.path.join(settings.MEDIA_ROOT, 'groceries_images'), exist_ok=True)
                    # Use original filename base with .jpg extension after compression
                    orig_name = getattr(img_file, 'name', 'upload.jpg')
                    base_name = os.path.splitext(os.path.basename(orig_name))[0]
                    filename = f"{base_name}.jpg"
                    rel_path = os.path.join('groceries_images', filename).replace('\\', '/')
                    abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
                    with open(abs_path, 'wb') as f:
                        f.write(compressed.read())
                    # Store relative path: media/groceries_images/filename.jpg
                    data['main_image'] = f"media/{rel_path}"
            
            # For grocery products, also handle business field name
            data['business'] = business.business_id
            product_serializer = GroceriesProductsSerializer(data=data, context={"request": request})
        elif is_fashion_business:
            if 'item_name' in data and 'name' not in data:
                data['name'] = data.get('item_name')
            if 'brand_name' in data and 'brand' not in data:
                data['brand'] = data.get('brand_name')
            if 'gst_percentage' in data and 'gst_rate_default' not in data:
                data['gst_rate_default'] = data.get('gst_percentage')
            if 'gst' in data and 'gst_rate_default' not in data:
                data['gst_rate_default'] = data.get('gst')
            if 'selling_price' in data and 'base_price' not in data:
                data['base_price'] = data.get('selling_price')

            # Accept integer category_id for R08 (frontend sends universal_category_id)
            if 'item_category' in data and not data.get('category') and not data.get('category_id'):
                try:
                    cat_name = str(data.get('item_category') or '').strip()
                    if cat_name:
                        cat_obj = UniversalCategory.objects.filter(category_name__iexact=cat_name, parent_category_id__isnull=True).first()
                        if cat_obj:
                            data['category'] = cat_obj.category_id
                except Exception:
                    pass
            # Frontend may send universal_category_id as 'category' or 'category_id' (integer)
            if 'category_id' in data and isinstance(data['category_id'], (int, str)):
                try:
                    data['category'] = int(data['category_id'])
                except Exception:
                    pass
            if 'category' in data and isinstance(data['category'], (int, str)):
                try:
                    data['category'] = int(data['category'])
                except Exception:
                    pass

            # Resolve subcategory by name and store as string for R08 (subcategory_id is now VARCHAR)
            if 'sub_category' in data and not data.get('subcategory'):
                sub_name = str(data.get('sub_category') or '').strip()
                if sub_name:
                    data['subcategory'] = sub_name
            # Also accept subcategory_id/subcategory as string directly
            if 'subcategory_id' in data and isinstance(data['subcategory_id'], str):
                data['subcategory'] = data['subcategory_id'].strip()
            if 'subcategory' in data and isinstance(data['subcategory'], str):
                data['subcategory'] = data['subcategory'].strip()

            variant_source_data = data.copy()

            def _save_uploaded_image(field_name, folder, target_field=None):
                if field_name not in request.FILES:
                    return
                img_file = request.FILES[field_name]
                compressed = compress_image(img_file)
                if not compressed:
                    return
                os.makedirs(os.path.join(settings.MEDIA_ROOT, folder), exist_ok=True)
                orig_name = getattr(img_file, 'name', 'upload.jpg')
                base_name = os.path.splitext(os.path.basename(orig_name))[0]
                filename = f"{base_name}.jpg"
                rel_path = os.path.join(folder, filename).replace('\\', '/')
                abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
                with open(abs_path, 'wb') as f:
                    f.write(compressed.read())
                data[target_field or field_name] = f"media/{rel_path}"

            # Use UUID-based filenames for R08 images (create and update)
            import uuid
            def _save_uploaded_image_uuid(field_name, folder, target_field=None):
                if field_name not in request.FILES:
                    return
                img_file = request.FILES[field_name]
                compressed = compress_image(img_file)
                if not compressed:
                    return
                os.makedirs(os.path.join(settings.MEDIA_ROOT, folder), exist_ok=True)
                # Generate UUID filename with .jpg extension
                unique_id = str(uuid.uuid4())
                filename = f"{unique_id}.jpg"
                rel_path = os.path.join(folder, filename).replace('\\', '/')
                abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
                with open(abs_path, 'wb') as f:
                    f.write(compressed.read())
                data[target_field or field_name] = f"media/{rel_path}"

            try:
                _save_uploaded_image_uuid('item_image', 'fashion_images', target_field='main_image')
                _save_uploaded_image_uuid('main_image', 'fashion_images')
                _save_uploaded_image_uuid('image2', 'fashion_images')
                _save_uploaded_image_uuid('image3', 'fashion_images')
                _save_uploaded_image_uuid('image4', 'fashion_images')
            except Exception as e:
                payload = {
                    "error": "Failed to save fashion product image",
                    "details": str(e),
                }
                if getattr(settings, 'DEBUG', False):
                    payload["trace"] = traceback.format_exc()
                return Response(payload, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            if 'category_id' in data and 'category' not in data:
                data['category'] = data.get('category_id')
            if 'subcategory_id' in data and 'subcategory' not in data:
                data['subcategory'] = data.get('subcategory_id')
            if 'hsn' in data and 'hsn_code' not in data:
                data['hsn_code'] = data.get('hsn')

            # Skip strict universal_Categories DB check for R08; rely on BusinessMapping validation below
            if not is_fashion_business:
                try:
                    if data.get('category') is not None:
                        with connection.cursor() as cursor:
                            cursor.execute("SELECT 1 FROM universal_Categories WHERE category_id = %s", [data.get('category')])
                            if cursor.fetchone() is None:
                                return Response({"error": "Invalid category_id"}, status=status.HTTP_400_BAD_REQUEST)
                    if data.get('subcategory') is not None:
                        with connection.cursor() as cursor:
                            cursor.execute("SELECT parent_category_id FROM universal_Categories WHERE category_id = %s", [data.get('subcategory')])
                            row = cursor.fetchone()
                            if row is None:
                                return Response({"error": "Invalid subcategory_id"}, status=status.HTTP_400_BAD_REQUEST)
                            parent_id = row[0]
                            if parent_id and str(parent_id) != str(data.get('category')):
                                return Response({"error": "subcategory_id does not belong to category_id"}, status=status.HTTP_400_BAD_REQUEST)
                except Exception:
                    pass

            # For R08, validate category_id against category_mapping (business selected categories)
            if data.get('category') is not None:
                try:
                    category_id_val = int(data.get('category'))
                except Exception:
                    return Response({"error": "Invalid category_id"}, status=status.HTTP_400_BAD_REQUEST)

                allowed_bids = [business.business_id]
                if getattr(business, 'master', None) and str(business.master) != str(business.business_id):
                    allowed_bids.append(business.master)

                placeholders_cm = ','.join(['%s'] * len(allowed_bids))
                with connection.cursor() as cursor:
                    cursor.execute(
                        f"SELECT 1 FROM category_mapping WHERE business_id IN ({placeholders_cm}) AND category_id = %s AND is_active = 1 LIMIT 1",
                        allowed_bids + [category_id_val]
                    )
                    if cursor.fetchone() is None:
                        return Response({"error": "Invalid category_id for this business"}, status=status.HTTP_400_BAD_REQUEST)

            allowed_product_fields = {
                'business_id', 'category', 'subcategory',
                'name', 'description', 'brand',
                'base_price', 'gst_rate_default', 'hsn_code',
                'main_image', 'image2', 'image3', 'image4',
                'rating', 'item_placed_at',
                'is_active'
            }
            data = {k: data.get(k) for k in allowed_product_fields if k in data}
            product_serializer = FashionProductSerializer(data=data, context={"request": request})
        else:
            # Regular product items use item_image (ImageField)
            if 'item_image' in request.FILES:
                # Compress the image before saving
                request.FILES['item_image'] = compress_image(request.FILES['item_image'])
            
            product_serializer = productItemsSerializer(data=data, context={"request": request})
        
        if not product_serializer.is_valid():
            print("R08: product_serializer.is_valid() == False")
            print(f"R08: product_serializer errors: {product_serializer.errors}")
            return Response(product_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        print("R08: product_serializer is valid; attempting product.save()")
        try:
            product = product_serializer.save()
            print(f"R08: product saved successfully: product_id={getattr(product, 'product_id', None)}")
        except Exception as e:
            print(f"R08: product_serializer.save() exception: {e}")
            payload = {
                "error": "Failed to create product",
                "details": str(e),
            }
            if getattr(settings, 'DEBUG', False):
                payload["trace"] = traceback.format_exc()
            return Response(payload, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Optional variant creation if provided (only for grocery products or R08)
        created_variant = None
        if is_grocery_business:
            variant_payload = None
            variant_data = data.get('variant')
            
            # Parse JSON string if variant comes from FormData
            if isinstance(variant_data, str):
                try:
                    variant_data = json.loads(variant_data)
                except (json.JSONDecodeError, ValueError):
                    variant_data = None
            
            if isinstance(variant_data, dict):
                variant_payload = variant_data
            else:
                # Accept flattened variant fields
                possible = ['sku','net_weight','net_weight_unit','size','original_cost','selling_price','charges','stock','mfg_date','expiry_date','is_active','status']
                if any(k in data for k in possible):
                    variant_payload = {k: data.get(k) for k in possible if k in data}

            if variant_payload:
                print(f"DEBUG: Creating variant with payload: {variant_payload}")
                if 'status' in variant_payload:
                    status_val = variant_payload.pop('status')
                    if isinstance(status_val, str):
                        try:
                            status_val_bool = status_val.strip().lower() in ('1', 'true', 'yes')
                        except Exception:
                            status_val_bool = False
                    else:
                        status_val_bool = bool(status_val)
                    variant_payload['is_active'] = status_val_bool
                vp = variant_payload.copy()
                vp['product'] = product.product_id
                print(f"DEBUG: Variant data with product_id: {vp}")
                variant_serializer = GroceriesProductVariantsSerializer(data=vp)
                if variant_serializer.is_valid():
                    created_variant = variant_serializer.save()
                    print(f"DEBUG: Variant created successfully: variant_id={created_variant.variant_id}")
                else:
                    # Log validation errors for debugging
                    print(f"DEBUG: Variant validation failed: {variant_serializer.errors}")
                    # Rollback product if variant invalid? Prefer partial success: return both errors and product created
                    return Response({
                        "message": "Product created, but variant invalid",
                        "product": GroceriesProductsSerializer(product, context={"request": request}).data,
                        "variant_errors": variant_serializer.errors
                    }, status=status.HTTP_201_CREATED)

        if is_fashion_business:
            try:
                print("R08: Starting variant assembly")
                variant_payload = None
                source_data = variant_source_data or {}
                print(f"R08: source_data keys: {list(source_data.keys())}")
                variant_data = source_data.get('variant')
                print(f"R08: raw variant_data: {variant_data} (type: {type(variant_data)})")
                if isinstance(variant_data, str):
                    try:
                        variant_data = json.loads(variant_data)
                        print(f"R08: parsed variant_data from JSON: {variant_data}")
                    except (json.JSONDecodeError, ValueError) as je:
                        print(f"R08: JSON decode failed: {je}")
                        variant_data = None
                if isinstance(variant_data, dict):
                    variant_payload = dict(variant_data)
                    print(f"R08: using variant_data dict as payload: {variant_payload}")
                else:
                    possible = [
                        'sku', 'barcode', 'selling_price', 'mrp',
                        'stock_qty', 'stock',
                        'net_weight', 'net_weight_unit',
                        'original_cost', 'charges',
                        'mfg_date', 'mfg_data', 'expiry_date',
                        'size', 'color', 'material', 'gender',
                        'attributes', 'is_active', 'status'
                    ]
                    if any(k in source_data for k in possible):
                        variant_payload = {k: source_data.get(k) for k in possible if k in source_data}
                        print(f"R08: built variant_payload from flattened fields: {variant_payload}")

                if not variant_payload:
                    active_val = source_data.get('is_active', source_data.get('status', getattr(product, 'is_active', True)))
                    if isinstance(active_val, str):
                        active_bool = active_val.strip().lower() in ('1', 'true', 'yes', 'y', 'on')
                    else:
                        active_bool = bool(active_val)

                    variant_payload = {
                        'selling_price': source_data.get('selling_price') or getattr(product, 'base_price', None) or 0,
                        'stock_qty': source_data.get('stock_qty') or source_data.get('stock') or 0,
                        'stock': source_data.get('stock') or source_data.get('stock_qty') or 0,
                        'is_active': active_bool,
                    }
                    print(f"R08: auto-built default variant_payload: {variant_payload}")

                if variant_payload:
                    print(f"R08: variant_payload before normalization: {variant_payload}")
                    if 'status' in variant_payload and 'is_active' not in variant_payload:
                        variant_payload['is_active'] = variant_payload.pop('status')
                        print("R08: mapped status -> is_active")

                    # Backward/forward compatibility for mfg date key
                    if 'mfg_data' in variant_payload and not variant_payload.get('mfg_date'):
                        variant_payload['mfg_date'] = variant_payload.pop('mfg_data')
                        print("R08: mapped mfg_data -> mfg_date")

                    # Keep both stock and stock_qty in sync when only one is provided
                    if 'stock' in variant_payload and 'stock_qty' not in variant_payload:
                        variant_payload['stock_qty'] = variant_payload.get('stock')
                        print("R08: synced stock -> stock_qty")
                    if 'stock_qty' in variant_payload and 'stock' not in variant_payload:
                        variant_payload['stock'] = variant_payload.get('stock_qty')
                        print("R08: synced stock_qty -> stock")

                    extra_attrs = {}
                    for k in [
                        'item_name', 'item_type', 'item_category',
                        'quantity', 'unit', 'weight',
                        'wallet_points_avaliablity', 'wallet_points_availablity', 'wallet_points',
                        'availability_timings',
                        'gst', 'gst_percentage'
                    ]:
                        if k in source_data and source_data.get(k) not in [None, '', 'null']:
                            extra_attrs[k] = source_data.get(k)
                    if extra_attrs:
                        print(f"R08: extra_attrs collected: {extra_attrs}")

                    if 'availability_timings' in extra_attrs and isinstance(extra_attrs.get('availability_timings'), str):
                        try:
                            extra_attrs['availability_timings'] = json.loads(extra_attrs.get('availability_timings'))
                            print("R08: parsed availability_timings JSON")
                        except Exception as ex:
                            print(f"R08: failed to parse availability_timings JSON: {ex}")
                            pass
                    if isinstance(variant_payload.get('attributes'), str):
                        try:
                            variant_payload['attributes'] = json.loads(variant_payload.get('attributes'))
                            print("R08: parsed attributes JSON")
                        except Exception as ex:
                            print(f"R08: failed to parse attributes JSON: {ex}")
                            pass

                    attrs_val = variant_payload.get('attributes')
                    if not isinstance(attrs_val, dict):
                        attrs_val = {}
                    attrs_val.update(extra_attrs)
                    variant_payload['attributes'] = attrs_val
                    print(f"R08: final attributes: {attrs_val}")

                    vp = variant_payload.copy()
                    vp['product'] = product.product_id
                    vp['business_id'] = business.business_id
                    allowed_variant_fields = {
                        'product', 'business_id', 'sku', 'barcode',
                        'selling_price', 'mrp', 'stock_qty',
                        'net_weight', 'net_weight_unit',
                        'original_cost', 'charges',
                        'stock', 'mfg_date', 'expiry_date',
                        'size', 'color', 'material', 'gender',
                        'attributes', 'is_active'
                    }
                    vp = {k: vp.get(k) for k in allowed_variant_fields if k in vp}
                    # Auto-generate SKU if missing to avoid hard failures
                    if not vp.get('sku'):
                        import re
                        base_name = getattr(product, 'name', '') or ''
                        clean_name = re.sub(r'[^a-zA-Z0-9]', '', base_name).upper()[:12]
                        size_part = re.sub(r'[^a-zA-Z0-9]', '', str(vp.get('size', ''))).upper()[:4]
                        color_part = re.sub(r'[^a-zA-Z0-9]', '', str(vp.get('color', ''))).upper()[:4]
                        vp['sku'] = f"{clean_name}{size_part}{color_part}{str(business.business_id)[-6:]}".strip()
                        print(f"R08: auto-generated SKU: {vp['sku']}")
                    print(f"R08: filtered vp for serializer: {vp}")
                    variant_serializer = FashionProductVariantSerializer(data=vp)
                    print(f"R08: variant_serializer created, is_valid: {variant_serializer.is_valid()}")
                    if not variant_serializer.is_valid():
                        print(f"R08: variant_serializer errors: {variant_serializer.errors}")
                    if variant_serializer.is_valid():
                        try:
                            created_variant = variant_serializer.save()
                            print(f"R08: variant saved successfully: {created_variant.variant_id}")
                        except Exception as e:
                            # Handle unique constraint on (business_id, sku) by appending suffix
                            if 'unique' in str(e).lower() and 'sku' in str(e).lower():
                                base_sku = vp.get('sku', '')
                                suffix = 1
                                while True:
                                    candidate_sku = f"{base_sku}-{suffix}"
                                    vp['sku'] = candidate_sku
                                    variant_serializer = FashionProductVariantSerializer(data=vp)
                                    if variant_serializer.is_valid():
                                        try:
                                            created_variant = variant_serializer.save()
                                            print(f"R08: variant saved successfully with new SKU {candidate_sku}: {created_variant.variant_id}")
                                            break
                                        except Exception:
                                            suffix += 1
                                            continue
                                    else:
                                        suffix += 1
                                        continue
                                print(f"R08: auto-fixed duplicate SKU to {candidate_sku}")
                            else:
                                raise e

                        try:
                            # Always set newest variant as default variant pointer
                            product.variant_id = created_variant.variant_id
                            product.save(update_fields=['variant_id'])
                            print(f"R08: product.variant_id updated to newest variant {created_variant.variant_id}")
                        except Exception as ve:
                            print(f"R08: failed to update product.variant_id: {ve}")
                        except Exception as e:
                            print(f"R08: variant_serializer.save() exception: {e}")
                            payload = {
                                "error": "Failed to create fashion variant",
                                "details": str(e),
                                "variant_payload": vp,
                                "product_id": getattr(product, 'product_id', None)
                            }
                            if getattr(settings, 'DEBUG', False):
                                payload["trace"] = traceback.format_exc()
                            return Response(payload, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                    else:
                        return Response({
                            "message": "Product created, but variant invalid",
                            "product": FashionProductSerializer(product, context={"request": request}).data,
                            "variant_errors": variant_serializer.errors
                        }, status=status.HTTP_201_CREATED)
                else:
                    print("R08: No variant_payload built; skipping variant creation")
            except Exception as e:
                print(f"R08: Top-level exception in variant assembly: {e}")
                payload = {
                    "error": "Failed to assemble fashion variant payload",
                    "details": str(e),
                    "source_data_keys": list(variant_source_data.keys()) if variant_source_data else [],
                }
                if getattr(settings, 'DEBUG', False):
                    payload["trace"] = traceback.format_exc()
                return Response(payload, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        # Prepare response based on product type
        if is_grocery_business:
            product_data = GroceriesProductsSerializer(product, context={"request": request}).data
            product_id_field = "product_id"
            product_id_value = product.product_id
        elif is_fashion_business:
            product_data = FashionProductSerializer(product, context={"request": request}).data
            product_id_field = "product_id"
            product_id_value = product.product_id
        else:
            product_data = productItemsSerializer(product, context={"request": request}).data
            product_id_field = "item_id"
            product_id_value = product.item_id

        response = {
            "message": "Product item added successfully",
            product_id_field: product_id_value,
            "product": product_data
        }
        if created_variant:
            if is_grocery_business:
                response["variant"] = GroceriesProductVariantsSerializer(created_variant).data
            elif is_fashion_business:
                response["variant"] = FashionProductVariantSerializer(created_variant).data

        return Response(response, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def bulk_upload_grocery_products(request):
    """Bulk upload grocery products, categories, and variants from a CSV file.

    This is a business-owner-facing wrapper around the consumer GroceriesBulkUploadView.

    Query params:
      - userID or user_id (required)
      - business_id (required)

    Body (multipart/form-data):
      - file: CSV, same format as /consumer/groceries-bulk-upload/:
          category_name, parent_category_name, gst_rate,
          product_name, brand_name, sub_category, description, main_image, is_organic, rating,
          sku, net_weight, net_weight_unit, size, original_cost, selling_price, charges,
          stock, mfg_date, expiry_date, is_active

      - Optional flags (in body): dry_run, all_or_nothing, update_existing, create_missing_categories, encoding
    """

    user_id = request.query_params.get('userID') or request.query_params.get('user_id')
    business_id = request.query_params.get('business_id')

    if not user_id or not business_id:
        return Response({"error": "userID/user_id and business_id are required"}, status=status.HTTP_400_BAD_REQUEST)

    # Validate user exists and is active
    try:
        user = Registration.objects.get(user_id=user_id, status=True)
    except Registration.DoesNotExist:
        return Response({"error": "Invalid user_id"}, status=status.HTTP_404_NOT_FOUND)

    # Validate business exists and is active
    try:
        business = Business.objects.get(business_id=business_id, status=True)
    except Business.DoesNotExist:
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

    # Only allow for grocery businesses (R01). Other types can still use addProductItems.
    if (business.businessType or '').strip().upper() != 'R01':
        return Response({"error": "Bulk grocery upload is only supported for R01 (grocery) businesses"}, status=status.HTTP_400_BAD_REQUEST)

    # Check if user is a POS/KOT counter user for this business
    is_pos_user = False
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT role FROM business_role_management
            WHERE assigned_to = %s AND business_id = %s AND status = 1
            """,
            [user_id, business_id]
        )
        row = cursor.fetchone()
        if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
            is_pos_user = True

    # For non-POS users, enforce BusinessMapping
    if not is_pos_user:
        if not BusinessMapping.objects.filter(user__user_id=user_id, business=business, status=True).exists():
            return Response({"error": "User does not have access to this business"}, status=status.HTTP_403_FORBIDDEN)

    # Ensure a file was uploaded
    upload = request.FILES.get('file') or request.FILES.get('csv') or request.FILES.get('data')
    if not upload:
        return Response({"error": "CSV file is required (field name 'file')"}, status=status.HTTP_400_BAD_REQUEST)

    # Delegate CSV parsing and DB operations to the existing consumer bulk upload view
    # That view already validates business_id and file/flags.
    underlying_view = GroceriesBulkUploadView()
    return underlying_view.post(request)

@api_view(['POST'])
def menuDetailView(request):
    if request.method == 'POST':
        menu_id = request.query_params.get("menu_id")
        
        if not menu_id:
            return Response({"error": "menu_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            # Get menu item details
            menu_item = MenuItems.objects.get(item_id=menu_id)
        except MenuItems.DoesNotExist:
            return Response({"error": "Menu item not found or inactive"}, status=status.HTTP_404_NOT_FOUND)
        
        # Serialize menu item details
        menu_serializer = MenuItemsSerializer(menu_item, context={"request": request})
        
        # Get BOM details for this menu item
        bom_items = BOM.objects.filter(product_id=menu_id)
        bom_serializer = BOMSerializer(bom_items, many=True)
        
        return Response({
            "menu_details": menu_serializer.data,
            "BOM_details": bom_serializer.data
        }, status=status.HTTP_200_OK)

@api_view(['POST'])
def productDetailView(request):
    if request.method == 'POST':
        product_id = request.query_params.get("product_id")
        
        if not product_id:
            return Response({"error": "product_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            # Get product item details
            product_item = productItems.objects.get(item_id=product_id)
        except productItems.DoesNotExist:
            return Response({"error": "Product item not found or inactive"}, status=status.HTTP_404_NOT_FOUND)
        
        # Serialize product item details
        product_serializer = productItemsSerializer(product_item, context={"request": request})
        
        # Get BOM details for this product item (if any)
        bom_items = BOM.objects.filter(product_id=product_id)
        bom_serializer = BOMSerializer(bom_items, many=True)
        
        return Response({
            "product_details": product_serializer.data,
            "BOM_details": bom_serializer.data
        }, status=status.HTTP_200_OK)



def _check_user_permissions(user_id, business_id):
    """
    Check if user has permission to access the business.
    Returns: (is_pos_user, allowed_business_ids)
    """
    is_pos_user = False
    allowed_business_ids = set()
    
    with connection.cursor() as cursor:
        # Check if user is POS/KOT/COUNTER for the specific business
        cursor.execute(
            """
            SELECT role, business_id FROM business_role_management
            WHERE assigned_to = %s 
              AND business_id COLLATE utf8mb4_0900_ai_ci = CAST(%s AS CHAR) COLLATE utf8mb4_0900_ai_ci 
              AND status = 1
            """,
            [user_id, business_id]
        )
        row = cursor.fetchone()
        
        if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
            is_pos_user = True
            allowed_business_ids.add(business_id)
        else:
            # Check if user is POS for a master business that has this business as a child
            cursor.execute(
                """
                SELECT brm.role, brm.business_id 
                FROM business_role_management brm
                INNER JOIN businesses b ON b.business_id COLLATE utf8mb4_0900_ai_ci = brm.business_id COLLATE utf8mb4_0900_ai_ci
                WHERE brm.assigned_to = %s 
                  AND brm.status = 1 
                  AND b.level = 'master'
                  AND b.status = 1
                  AND EXISTS (
                      SELECT 1 FROM businesses child 
                      WHERE child.master COLLATE utf8mb4_0900_ai_ci = brm.business_id COLLATE utf8mb4_0900_ai_ci 
                      AND child.business_id COLLATE utf8mb4_0900_ai_ci = %s 
                      AND child.status = 1
                  )
                """,
                [user_id, business_id]
            )
            master_row = cursor.fetchone()
            
            if master_row and master_row[0] and master_row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                is_pos_user = True
                pos_master_business_id = master_row[1]
                allowed_business_ids.add(pos_master_business_id)
                
                # Get all child businesses
                cursor.execute(
                    """
                    SELECT business_id FROM businesses 
                    WHERE master COLLATE utf8mb4_0900_ai_ci = CAST(%s AS CHAR) COLLATE utf8mb4_0900_ai_ci 
                      AND status = 1
                    """,
                    [pos_master_business_id]
                )
                child_businesses = cursor.fetchall()
                for child in child_businesses:
                    allowed_business_ids.add(child[0])
    
    return is_pos_user, allowed_business_ids


def _validate_product_access(product_item, grocery_product, is_grocery, business_id, is_pos_user, allowed_business_ids):
    """
    Validate if user has access to the product.
    Returns: (is_valid, error_response)
    """
    if is_grocery:
        product_business_id = str(grocery_product.business.business_id)
        
        if is_pos_user:
            allowed_ids_str = {str(bid) for bid in allowed_business_ids}
            if product_business_id not in allowed_ids_str:
                return False, Response({
                    "error": "Grocery product doesn't belong to an allowed business",
                    "product_business_id": product_business_id,
                    "allowed_business_ids": list(allowed_ids_str)
                }, status=status.HTTP_403_FORBIDDEN)
        else:
            if product_business_id != str(business_id):
                return False, Response({
                    "error": "Grocery product doesn't belong to this business",
                    "product_business_id": product_business_id,
                    "requested_business_id": str(business_id)
                }, status=status.HTTP_403_FORBIDDEN)
    else:
        if not product_item.status:
            return False, Response({"error": "Product item is already deleted"}, status=status.HTTP_410_GONE)
        
        item_business_id = str(product_item.business_id.business_id)
        
        if is_pos_user:
            allowed_ids_str = {str(bid) for bid in allowed_business_ids}
            if item_business_id not in allowed_ids_str:
                return False, Response({
                    "error": "Product item doesn't belong to an allowed business",
                    "item_business_id": item_business_id,
                    "allowed_business_ids": list(allowed_ids_str)
                }, status=status.HTTP_403_FORBIDDEN)
        else:
            if item_business_id != str(business_id):
                return False, Response({
                    "error": "Product item doesn't belong to this business",
                    "item_business_id": item_business_id,
                    "requested_business_id": str(business_id)
                }, status=status.HTTP_403_FORBIDDEN)
    
    return True, None


def _update_grocery_variant(variant_data, product):
    """
    Update or create grocery product variant using raw SQL to avoid collation issues.
    Returns: (success, variant_response_or_error)
    """
    if not variant_data or not isinstance(variant_data, dict):
        return True, None
    
    from django.db import connection
    
    print(f"[VARIANT UPDATE] Product ID: {product.product_id}, Business: {product.business.business_id}")
    print(f"[VARIANT UPDATE] Variant data received: {variant_data}")
    
    # Get existing variant using raw SQL to avoid any ORM queries
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT variant_id FROM Groceries_ProductVariants_1 
            WHERE product_id = %s 
            LIMIT 1
        """, [product.product_id])
        variant_row = cursor.fetchone()
    
    if not variant_row:
        print(f"[VARIANT UPDATE] No existing variant found, will create new one")
        existing_variant = None
        variant_id = None
    else:
        variant_id = variant_row[0]
        print(f"[VARIANT UPDATE] Found existing variant_id: {variant_id}")
        # Create a minimal object just to hold the variant_id
        existing_variant = type('obj', (object,), {'variant_id': variant_id})()
    
    # Map field names
    if 'status' in variant_data:
        variant_data['is_active'] = variant_data.pop('status')
    
    # Remove fields that shouldn't be updated
    fields_to_remove = ['product', 'variant_id', 'created_at', 'sku', 'net_weight_unit', 'size']
    for field in fields_to_remove:
        variant_data.pop(field, None)
    
    # Remove null/empty date fields
    if 'mfg_date' in variant_data and variant_data['mfg_date'] in [None, '', 'null']:
        variant_data.pop('mfg_date', None)
    if 'expiry_date' in variant_data and variant_data['expiry_date'] in [None, '', 'null']:
        variant_data.pop('expiry_date', None)
    
    try:
        if existing_variant:
            # Use raw SQL UPDATE to bypass ORM collation issues
            # Only update numeric and boolean fields
            update_fields = []
            update_values = []
            
            if 'original_cost' in variant_data:
                update_fields.append('original_cost = %s')
                update_values.append(variant_data['original_cost'])
            
            if 'selling_price' in variant_data:
                update_fields.append('selling_price = %s')
                update_values.append(variant_data['selling_price'])
            
            if 'charges' in variant_data:
                update_fields.append('charges = %s')
                update_values.append(variant_data['charges'])
            
            if 'stock' in variant_data:
                update_fields.append('stock = %s')
                update_values.append(variant_data['stock'])
            
            if 'is_active' in variant_data:
                update_fields.append('is_active = %s')
                update_values.append(1 if variant_data['is_active'] else 0)
            
            if 'net_weight' in variant_data:
                update_fields.append('net_weight = %s')
                update_values.append(variant_data['net_weight'])
            
            if update_fields:
                update_values.append(existing_variant.variant_id)
                
                with connection.cursor() as cursor:
                    sql = f"""
                        UPDATE Groceries_ProductVariants_1 
                        SET {', '.join(update_fields)}
                        WHERE variant_id = %s
                    """
                    cursor.execute(sql, update_values)
                
                # Fetch updated variant using raw SQL to avoid ORM completely
                with connection.cursor() as cursor:
                    cursor.execute("""
                        SELECT variant_id, product_id, sku, net_weight, net_weight_unit, 
                               size, original_cost, selling_price, charges, stock, 
                               mfg_date, expiry_date, is_active, created_at, updated_at
                        FROM Groceries_ProductVariants_1
                        WHERE variant_id = %s
                    """, [existing_variant.variant_id])
                    row = cursor.fetchone()
                    
                    if row:
                        variant_dict = {
                            'variant_id': row[0],
                            'product': row[1],
                            'sku': row[2],
                            'net_weight': row[3],
                            'net_weight_unit': row[4],
                            'size': row[5],
                            'original_cost': str(row[6]) if row[6] else None,
                            'selling_price': str(row[7]) if row[7] else None,
                            'charges': str(row[8]) if row[8] else None,
                            'stock': row[9],
                            'mfg_date': row[10],
                            'expiry_date': row[11],
                            'is_active': row[12],
                            'created_at': row[13],
                            'updated_at': row[14]
                        }
                        return True, variant_dict
                    else:
                        return True, GroceriesProductVariantsSerializer(existing_variant).data
            else:
                # No fields to update
                return True, GroceriesProductVariantsSerializer(existing_variant).data
        else:
            # Create new variant using raw SQL INSERT
            print(f"[VARIANT UPDATE] Creating new variant for product {product.product_id}")
            
            # Generate SKU if not provided
            if 'sku' not in variant_data or not variant_data.get('sku'):
                import re
                product_name = product.product_name
                clean_name = re.sub(r'[^a-zA-Z0-9\s]', '', product_name)
                clean_name = clean_name.lower().replace(' ', '')
                
                if variant_data.get('net_weight') and variant_data.get('net_weight_unit'):
                    sku = f"{clean_name}_{variant_data['net_weight']}{variant_data['net_weight_unit']}"
                elif variant_data.get('size'):
                    clean_size = re.sub(r'[^a-zA-Z0-9]', '', str(variant_data['size']).lower())
                    sku = f"{clean_name}_{clean_size}"
                else:
                    sku = clean_name
                
                # Ensure uniqueness
                base_sku = sku
                counter = 1
                with connection.cursor() as cursor:
                    while True:
                        cursor.execute("SELECT COUNT(*) FROM Groceries_ProductVariants_1 WHERE sku = %s", [sku])
                        if cursor.fetchone()[0] == 0:
                            break
                        sku = f"{base_sku}_{counter}"
                        counter += 1
                
                variant_data['sku'] = sku
            
            # Build INSERT query
            insert_fields = ['product_id', 'sku']
            insert_values = [product.product_id, variant_data['sku']]
            
            field_mapping = {
                'net_weight': 'net_weight',
                'net_weight_unit': 'net_weight_unit',
                'size': 'size',
                'original_cost': 'original_cost',
                'selling_price': 'selling_price',
                'charges': 'charges',
                'stock': 'stock',
                'mfg_date': 'mfg_date',
                'expiry_date': 'expiry_date',
                'is_active': 'is_active'
            }
            
            for key, db_field in field_mapping.items():
                if key in variant_data and variant_data[key] is not None:
                    insert_fields.append(db_field)
                    insert_values.append(variant_data[key])
            
            placeholders = ', '.join(['%s'] * len(insert_values))
            fields_str = ', '.join(insert_fields)
            
            with connection.cursor() as cursor:
                sql = f"""
                    INSERT INTO Groceries_ProductVariants_1 ({fields_str})
                    VALUES ({placeholders})
                """
                cursor.execute(sql, insert_values)
                new_variant_id = cursor.lastrowid
            
            # Fetch the created variant
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT variant_id, product_id, sku, net_weight, net_weight_unit, 
                           size, original_cost, selling_price, charges, stock, 
                           mfg_date, expiry_date, is_active, created_at, updated_at
                    FROM Groceries_ProductVariants_1
                    WHERE variant_id = %s
                """, [new_variant_id])
                row = cursor.fetchone()
                
                if row:
                    variant_dict = {
                        'variant_id': row[0],
                        'product': row[1],
                        'sku': row[2],
                        'net_weight': row[3],
                        'net_weight_unit': row[4],
                        'size': row[5],
                        'original_cost': str(row[6]) if row[6] else None,
                        'selling_price': str(row[7]) if row[7] else None,
                        'charges': str(row[8]) if row[8] else None,
                        'stock': row[9],
                        'mfg_date': row[10],
                        'expiry_date': row[11],
                        'is_active': row[12],
                        'created_at': row[13],
                        'updated_at': row[14]
                    }
                    return True, variant_dict
                else:
                    return False, {"error": "Failed to create variant"}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return False, {
            "error": "Failed to update variant",
            "details": str(e)
        }


def _handle_grocery_update(request, grocery_product, request_data, request_files, partial):
    """Handle grocery product update logic.
    Returns: Response object
    """
    print(f"[GROCERY UPDATE] Starting update for product_id: {grocery_product.product_id}")
    print(f"[GROCERY UPDATE] Request data keys: {list(request_data.keys())}")
    print(f"[GROCERY UPDATE] Request files keys: {list(request_files.keys())}")
    
    # Create a mutable copy of the request data, excluding file objects
    data = {k: v for k, v in request_data.items() if not hasattr(v, 'read')}
    
    # Remove fields that shouldn't be updated
    fields_to_remove = ['business', 'business_name', 'category_name', 'product_image', 'created_at', 'updated_at', 'product_id']
    for field in fields_to_remove:
        data.pop(field, None)
    
    # Handle null/empty values
    if 'main_image' in data and data['main_image'] in [None, '', 'null']:
        data.pop('main_image', None)
    if 'category' not in data or data.get('category') in [None, '']:
        data.pop('category', None)
    if 'is_visible' in data and data.get('is_visible') in [None, '', 'null']:
        data.pop('is_visible', None)

    if 'is_customizable' in data:
        v = data.get('is_customizable')
        if v in [None, '', 'null']:
            data.pop('is_customizable', None)
        elif isinstance(v, str):
            data['is_customizable'] = v.strip().lower() in ('1', 'true', 'yes', 'y')
        else:
            data['is_customizable'] = bool(v)
    
    # Handle image upload
    if 'main_image' in request_files:
        img_file = request_files['main_image']
        compressed = compress_image(img_file)
        if compressed:
            os.makedirs(os.path.join(settings.MEDIA_ROOT, 'groceries_images'), exist_ok=True)
            orig_name = getattr(img_file, 'name', 'upload.jpg')
            base_name = os.path.splitext(os.path.basename(orig_name))[0]
            filename = f"{base_name}.jpg"
            rel_path = os.path.join('groceries_images', filename).replace('\\', '/')
            abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
            with open(abs_path, 'wb') as f:
                f.write(compressed.read())
            data['main_image'] = f"media/{rel_path}"
    
    # Extract and parse variant data
    variant_data = data.pop('variant', None)
    print(f"[GROCERY UPDATE] Raw variant_data type: {type(variant_data)}, value: {variant_data}")
    
    if variant_data and isinstance(variant_data, str):
        try:
            import json
            variant_data = json.loads(variant_data)
            print(f"[GROCERY UPDATE] Parsed variant_data from JSON: {variant_data}")
        except (json.JSONDecodeError, ValueError) as e:
            print(f"[GROCERY UPDATE] Failed to parse variant JSON: {e}")
            return Response({
                "error": "Invalid variant data format",
                "details": f"Variant must be valid JSON: {str(e)}"
            }, status=status.HTTP_400_BAD_REQUEST)
    
    # Update product
    serializer = GroceriesProductsSerializer(
        grocery_product,
        data=data,
        partial=partial,
        context={"request": request}
    )
    
    if not serializer.is_valid():
        return Response({
            "error": "Validation failed",
            "details": serializer.errors,
            "data_received": dict(data)
        }, status=status.HTTP_400_BAD_REQUEST)
    
    updated_product = serializer.save()
    
    # Update variant if provided
    variant_response = None
    if variant_data:
        print(f"[GROCERY UPDATE] Calling _update_grocery_variant with data: {variant_data}")
        success, result = _update_grocery_variant(variant_data, updated_product)
        print(f"[GROCERY UPDATE] Variant update result - Success: {success}, Result: {result}")
        if not success:
            print(f"[GROCERY UPDATE] Variant update failed, returning error response")
            return Response(result, status=status.HTTP_400_BAD_REQUEST)
        variant_response = result
        print(f"[GROCERY UPDATE] Variant updated successfully")
    
    response_data = {
        "message": "Grocery product updated successfully",
        "product_id": updated_product.product_id,
        "product": serializer.data
    }
    if variant_response:
        response_data["variant"] = variant_response
    
    return Response(response_data, status=status.HTTP_200_OK)


def _handle_fashion_update(request, fashion_product, request_data, request_files, partial, business):
    data = {k: v for k, v in request_data.items() if not hasattr(v, 'read')}

    fields_to_remove = ['business', 'business_name', 'category_name', 'product_image', 'created_at', 'updated_at', 'product_id']
    for field in fields_to_remove:
        data.pop(field, None)

    for img_field in ['main_image', 'image2', 'image3', 'image4']:
        if img_field in data and data[img_field] in [None, '', 'null']:
            data.pop(img_field, None)

    def _save_uploaded_image(field_name, folder, target_field=None):
        if field_name not in request_files:
            return
        img_file = request_files[field_name]
        compressed = compress_image(img_file)
        if not compressed:
            return
        os.makedirs(os.path.join(settings.MEDIA_ROOT, folder), exist_ok=True)
        orig_name = getattr(img_file, 'name', 'upload.jpg')
        base_name = os.path.splitext(os.path.basename(orig_name))[0]
        filename = f"{base_name}.jpg"
        rel_path = os.path.join(folder, filename).replace('\\', '/')
        abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
        with open(abs_path, 'wb') as f:
            f.write(compressed.read())
        data[target_field or field_name] = f"media/{rel_path}"

    # Use UUID-based filenames for R08 images (update)
    import uuid
    def _save_uploaded_image_uuid(field_name, folder, target_field=None):
        if field_name not in request_files:
            return
        img_file = request_files[field_name]
        compressed = compress_image(img_file)
        if not compressed:
            return
        os.makedirs(os.path.join(settings.MEDIA_ROOT, folder), exist_ok=True)
        # Generate UUID filename with .jpg extension
        unique_id = str(uuid.uuid4())
        filename = f"{unique_id}.jpg"
        rel_path = os.path.join(folder, filename).replace('\\', '/')
        abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
        with open(abs_path, 'wb') as f:
            f.write(compressed.read())
        data[target_field or field_name] = f"media/{rel_path}"

    _save_uploaded_image_uuid('item_image', 'fashion_images', target_field='main_image')
    _save_uploaded_image_uuid('main_image', 'fashion_images')
    _save_uploaded_image_uuid('image2', 'fashion_images')
    _save_uploaded_image_uuid('image3', 'fashion_images')
    _save_uploaded_image_uuid('image4', 'fashion_images')

    if 'item_name' in data and 'name' not in data:
        data['name'] = data.get('item_name')
    if 'brand_name' in data and 'brand' not in data:
        data['brand'] = data.get('brand_name')
    if 'gst_percentage' in data and 'gst_rate_default' not in data:
        data['gst_rate_default'] = data.get('gst_percentage')
    if 'gst' in data and 'gst_rate_default' not in data:
        data['gst_rate_default'] = data.get('gst')
    if 'selling_price' in data and 'base_price' not in data:
        data['base_price'] = data.get('selling_price')

    if 'item_category' in data and not data.get('category') and not data.get('category_id'):
        try:
            cat_name = str(data.get('item_category') or '').strip()
            if cat_name:
                cat_obj = UniversalCategory.objects.filter(category_name__iexact=cat_name, parent_category_id__isnull=True).first()
                if cat_obj:
                    data['category'] = cat_obj.category_id
        except Exception:
            pass

    if 'category_id' in data and 'category' not in data:
        data['category'] = data.get('category_id')
    if 'subcategory_id' in data and 'subcategory' not in data:
        data['subcategory'] = data.get('subcategory_id')
    if 'hsn' in data and 'hsn_code' not in data:
        data['hsn_code'] = data.get('hsn')

    variant_source_data = dict(data)
    variant_data = data.pop('variant', None)
    if variant_data and isinstance(variant_data, str):
        try:
            variant_data = json.loads(variant_data)
        except (json.JSONDecodeError, ValueError):
            return Response({
                "error": "Invalid variant data format",
                "details": "Variant must be valid JSON"
            }, status=status.HTTP_400_BAD_REQUEST)

    if not variant_data:
        possible = [
            'sku', 'barcode', 'selling_price', 'mrp',
            'stock_qty', 'stock',
            'net_weight', 'net_weight_unit',
            'original_cost', 'charges',
            'mfg_date', 'mfg_data', 'expiry_date',
            'size', 'color', 'material', 'gender',
            'attributes', 'is_active', 'status'
        ]
        if any(k in variant_source_data for k in possible):
            variant_data = {k: variant_source_data.get(k) for k in possible if k in variant_source_data}

    if isinstance(variant_data, dict):
        if 'mfg_data' in variant_data and not variant_data.get('mfg_date'):
            variant_data['mfg_date'] = variant_data.pop('mfg_data')

        if 'stock' in variant_data and 'stock_qty' not in variant_data:
            variant_data['stock_qty'] = variant_data.get('stock')
        if 'stock_qty' in variant_data and 'stock' not in variant_data:
            variant_data['stock'] = variant_data.get('stock_qty')

        extra_attrs = {}
        for k in [
            'item_name', 'item_type', 'item_category',
            'quantity', 'unit', 'weight',
            'wallet_points_avaliablity', 'wallet_points_availablity', 'wallet_points',
            'availability_timings',
            'gst', 'gst_percentage'
        ]:
            if k in variant_source_data and variant_source_data.get(k) not in [None, '', 'null']:
                extra_attrs[k] = variant_source_data.get(k)

        if 'availability_timings' in extra_attrs and isinstance(extra_attrs.get('availability_timings'), str):
            try:
                extra_attrs['availability_timings'] = json.loads(extra_attrs.get('availability_timings'))
            except Exception:
                pass

        attrs_val = variant_data.get('attributes')
        if isinstance(attrs_val, str):
            try:
                attrs_val = json.loads(attrs_val)
            except Exception:
                pass
        if not isinstance(attrs_val, dict):
            attrs_val = {}
        attrs_val.update(extra_attrs)
        if attrs_val:
            variant_data['attributes'] = attrs_val

    allowed_product_fields = {
        'category', 'subcategory',
        'name', 'description', 'brand',
        'base_price', 'gst_rate_default', 'hsn_code',
        'main_image', 'image2', 'image3', 'image4',
        'rating', 'item_placed_at',
        'is_active'
    }
    data = {k: data.get(k) for k in allowed_product_fields if k in data}

    serializer = FashionProductSerializer(
        fashion_product,
        data=data,
        partial=partial,
        context={"request": request}
    )

    if not serializer.is_valid():
        return Response({
            "error": "Validation failed",
            "details": serializer.errors,
            "data_received": dict(data)
        }, status=status.HTTP_400_BAD_REQUEST)

    updated_product = serializer.save()

    variant_response = None
    if variant_data and isinstance(variant_data, dict):
        if 'status' in variant_data and 'is_active' not in variant_data:
            variant_data['is_active'] = variant_data.pop('status')

        variant_id = variant_data.get('variant_id') or variant_data.get('id')
        if variant_id:
            try:
                variant_obj = FashionProductVariant.objects.get(
                    variant_id=variant_id,
                    product=updated_product,
                    business_id=business.business_id
                )
            except FashionProductVariant.DoesNotExist:
                return Response({"error": "Invalid variant_id"}, status=status.HTTP_400_BAD_REQUEST)

            variant_serializer = FashionProductVariantSerializer(
                variant_obj,
                data=variant_data,
                partial=True,
                context={"request": request}
            )
        else:
            existing_one = None
            try:
                prod_vid = getattr(updated_product, 'variant_id', None)
                if prod_vid:
                    existing_one = FashionProductVariant.objects.filter(
                        variant_id=prod_vid,
                        product=updated_product,
                        business_id=business.business_id
                    ).first()
                if not existing_one:
                    existing_one = FashionProductVariant.objects.filter(
                        product=updated_product,
                        business_id=business.business_id
                    ).order_by('variant_id').first()
            except Exception:
                existing_one = None

            if existing_one:
                variant_serializer = FashionProductVariantSerializer(
                    existing_one,
                    data=variant_data,
                    partial=True,
                    context={"request": request}
                )
            else:
                vp = dict(variant_data)
                vp['product'] = updated_product.product_id
                vp['business_id'] = business.business_id
                allowed_variant_fields = {
                    'product', 'business_id', 'sku', 'barcode',
                    'selling_price', 'mrp', 'stock_qty',
                    'net_weight', 'net_weight_unit',
                    'original_cost', 'charges',
                    'stock', 'mfg_date', 'expiry_date',
                    'size', 'color', 'material', 'gender',
                    'attributes', 'is_active'
                }
                vp = {k: vp.get(k) for k in allowed_variant_fields if k in vp}
                variant_serializer = FashionProductVariantSerializer(data=vp, context={"request": request})

        if variant_serializer.is_valid():
            variant_obj = variant_serializer.save()
            variant_response = FashionProductVariantSerializer(variant_obj, context={"request": request}).data
            try:
                if not getattr(updated_product, 'variant_id', None):
                    updated_product.variant_id = variant_obj.variant_id
                    updated_product.save(update_fields=['variant_id'])
            except Exception:
                pass
        else:
            return Response({
                "message": "Product updated, but variant invalid",
                "product_id": updated_product.product_id,
                "product": FashionProductSerializer(updated_product, context={"request": request}).data,
                "variant_errors": variant_serializer.errors
            }, status=status.HTTP_200_OK)

    response_data = {
        "message": "Fashion product updated successfully",
        "product_id": updated_product.product_id,
        "product": FashionProductSerializer(updated_product, context={"request": request}).data
    }
    if variant_response:
        response_data["variant"] = variant_response
    return Response(response_data, status=status.HTTP_200_OK)


def _handle_menu_item_update(request, product_item, request_data, request_files, partial):
    """Handle menu/product item update logic.
    Returns: Response object
    """
    # Handle image compression
    if 'item_image' in request_files:
        request_files['item_image'] = compress_image(request_files['item_image'])

    data = request_data.copy() if hasattr(request_data, 'copy') else dict(request_data)
    data.pop('is_visible', None)
    
    serializer = productItemsSerializer(
        product_item,
        data=data,
        partial=partial,
        context={"request": request}
    )
    
    if serializer.is_valid():
        updated_product_item = serializer.save()
        return Response({
            "message": "Product item updated successfully",
            "item_id": updated_product_item.item_id,
            "product_item_details": serializer.data
        }, status=status.HTTP_200_OK)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def updateProductItems(request, item_id):
    """
    Retrieve, update or delete product items. Handles both:
    - productItems (retail products with item_id)
    - GroceriesProducts (grocery products with product_id)
    """
    # Validate required parameters
    user_id = request.query_params.get("user_id")
    business_id = request.query_params.get("business_id")
    
    if not user_id or not business_id or not item_id:
        return Response({
            "error": "user_id, business_id and item_id are required"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    # Validate user and business
    try:
        user = Registration.objects.get(user_id=user_id, status=True)
    except Registration.DoesNotExist:
        return Response({"error": "Invalid user_id"}, status=status.HTTP_404_NOT_FOUND)
    
    try:
        business = Business.objects.get(business_id=business_id, status=True)
    except Business.DoesNotExist:
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)
    
    # Check user permissions
    is_pos_user, allowed_business_ids = _check_user_permissions(user_id, business_id)
    
    # Validate business mapping for non-POS users
    if not is_pos_user:
        if not BusinessMapping.objects.filter(user_id=user_id, business_id=business_id).exists():
            return Response({
                "error": "User does not have access to this business"
            }, status=status.HTTP_403_FORBIDDEN)
    
    bt = (business.businessType or '').strip().upper()
    if bt == 'R08':
        try:
            fashion_product = FashionProduct.objects.get(product_id=item_id)
        except FashionProduct.DoesNotExist:
            return Response({
                "error": "Invalid item_id - not found in fashion_products"
            }, status=status.HTTP_404_NOT_FOUND)

        # Validate business ownership/access
        product_business_id = str(getattr(fashion_product.business_id, 'business_id', None))
        if is_pos_user:
            allowed_ids_str = {str(bid) for bid in allowed_business_ids}
            if product_business_id not in allowed_ids_str:
                return Response({
                    "error": "Fashion product doesn't belong to an allowed business",
                    "product_business_id": product_business_id,
                    "allowed_business_ids": list(allowed_ids_str)
                }, status=status.HTTP_403_FORBIDDEN)
        else:
            if product_business_id != str(business_id):
                return Response({
                    "error": "Fashion product doesn't belong to this business",
                    "product_business_id": product_business_id,
                    "requested_business_id": str(business_id)
                }, status=status.HTTP_403_FORBIDDEN)

        if request.method == 'GET':
            serializer = FashionProductWithVariantsSerializer(fashion_product, context={"request": request})
            return Response(serializer.data, status=status.HTTP_200_OK)

        if request.method in ['PUT', 'PATCH']:
            partial = request.method == 'PATCH'
            return _handle_fashion_update(request, fashion_product, request.data, request.FILES, partial, business)

        if request.method == 'DELETE':
            fashion_product.is_active = False
            fashion_product.save(update_fields=['is_active'])
            try:
                FashionProductVariant.objects.filter(product=fashion_product).update(is_active=False)
            except Exception:
                pass
            return Response({
                "message": "Fashion product deleted successfully",
                "product_id": fashion_product.product_id
            }, status=status.HTTP_200_OK)

    # Find product in productItems or GroceriesProducts
    product_item = None
    grocery_product = None
    is_grocery = False
    
    try:
        product_item = productItems.objects.get(item_id=item_id)
    except productItems.DoesNotExist:
        try:
            grocery_product = GroceriesProducts.objects.get(product_id=item_id)
            is_grocery = True
        except GroceriesProducts.DoesNotExist:
            return Response({
                "error": "Invalid item_id - not found in productItems or GroceriesProducts"
            }, status=status.HTTP_404_NOT_FOUND)
    
    # Validate product access
    is_valid, error_response = _validate_product_access(
        product_item, grocery_product, is_grocery, 
        business_id, is_pos_user, allowed_business_ids
    )
    if not is_valid:
        return error_response
    
    # Handle GET
    if request.method == 'GET':
        if is_grocery:
            serializer = GroceriesProductsSerializer(grocery_product)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            serializer = productItemsSerializer(product_item)
            return Response(serializer.data, status=status.HTTP_200_OK)
    
    # Handle UPDATE
    if request.method in ['PUT', 'PATCH']:
        partial = request.method == 'PATCH'
        
        if is_grocery:
            return _handle_grocery_update(request, grocery_product, request.data, request.FILES, partial)
        else:
            return _handle_menu_item_update(request, product_item, request.data, request.FILES, partial)
    
    # Handle DELETE
    elif request.method == 'DELETE':
        if is_grocery:
            product_name = grocery_product.product_name
            product_id = grocery_product.product_id
            grocery_product.delete()
            return Response({
                "message": f"Grocery product '{product_name}' deleted successfully",
                "product_id": product_id
            }, status=status.HTTP_200_OK)
        else:
            product_item.status = False
            product_item.is_active = False
            product_item.save()
            return Response({
                "message": "Product item deleted successfully",
                "item_id": product_item.item_id
            }, status=status.HTTP_200_OK)

@api_view(['GET'])
def search_grocery_skus(request):
    user_id = request.query_params.get('user_id') or request.query_params.get('userID')
    business_id = request.query_params.get('business_id')
    q = request.query_params.get('q') or request.query_params.get('search')
    in_stock_only = request.query_params.get('in_stock_only')
    is_active = request.query_params.get('is_active')
    category_id = request.query_params.get('category_id')
    try:
        limit = int(request.query_params.get('limit', 20))
        offset = int(request.query_params.get('offset', 0))
        if limit > 100:
            limit = 100
        if limit < 1:
            limit = 20
        if offset < 0:
            offset = 0
    except ValueError:
        return Response({"error": "Invalid limit/offset"}, status=status.HTTP_400_BAD_REQUEST)

    if not user_id or not business_id:
        return Response({"error": "user_id and business_id are required"}, status=status.HTTP_400_BAD_REQUEST)

    # Ownership/access check
    business = None
    try:
        business = Business.objects.get(business_id=business_id, status=True)
    except Business.DoesNotExist:
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)
    if not BusinessMapping.objects.filter(user__user_id=user_id, business=business).exists():
        return Response({"error": "User does not have access to this business"}, status=status.HTTP_403_FORBIDDEN)

    qs = GroceriesProductVariants.objects.select_related('product', 'product__category').filter(
        product__business_id=business_id
    )

    if q:
        qs = qs.filter(
            Q(sku__icontains=q) |
            Q(product__product_name__icontains=q) |
            Q(product__brand_name__icontains=q)
        )

    if in_stock_only is not None:
        val = str(in_stock_only).lower()
        if val in ('1', 'true', 'yes'):
            qs = qs.filter(stock__gt=0)

    if is_active is not None:
        val = str(is_active).lower()
        if val in ('1', 'true', 'yes'):
            qs = qs.filter(is_active=True)
        elif val in ('0', 'false', 'no'):
            qs = qs.filter(is_active=False)

    if category_id:
        qs = qs.filter(product__category_id=category_id)

    total = qs.count()
    items = list(
        qs.order_by('product__product_name', 'sku')[offset:offset+limit]
    )

    results = []
    for v in items:
        p = v.product
        results.append({
            "variant_id": v.variant_id,
            "sku": v.sku,
            "product_id": p.product_id,
            "product_name": p.product_name,
            "brand_name": p.brand_name,
            "category_id": getattr(p.category, 'category_id', None),
            "category_name": getattr(p.category, 'category_name', None),
            "net_weight": v.net_weight,
            "net_weight_unit": v.net_weight_unit,
            "size": v.size,
            "original_cost": v.original_cost,
            "selling_price": v.selling_price,
            "charges": v.charges,
            "stock": v.stock,
            "is_active": v.is_active,
            "is_visible": True if getattr(p, 'is_visible', None) is None else bool(getattr(p, 'is_visible')),
        })


    return Response({
        "results": results,
        "total": total,
        "offset": offset,
        "limit": limit
    }, status=status.HTTP_200_OK)

@api_view(['GET'])
def list_menu_items(request):
    user_id = request.query_params.get('userID') or request.query_params.get('user_id')
    business_id = request.query_params.get('business_id')
    search = request.query_params.get('search') or request.query_params.get('q')
    category = request.query_params.get('category')
    is_active = request.query_params.get('is_active')
    try:
        limit = int(request.query_params.get('limit', 20))
        offset = int(request.query_params.get('offset', 0))
        if limit > 100:
            limit = 100
        if limit < 1:
            limit = 20
        if offset < 0:
            offset = 0
    except ValueError:
        return Response({"error": "Invalid limit/offset"}, status=status.HTTP_400_BAD_REQUEST)

    if not user_id or not business_id:
        return Response({"error": "userID and business_id are required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        business = Business.objects.get(business_id=business_id, status=True)
    except Business.DoesNotExist:
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

    # Check if user is a POS/KOT counter user
    is_pos_user = False
    pos_master_business_id = None
    with connection.cursor() as cursor:
        # First check if user is POS for the specific business_id
        cursor.execute(
            """
            SELECT role, business_id FROM business_role_management
            WHERE assigned_to = %s AND business_id = %s AND status = 1
            """,
            [user_id, business_id]
        )
        row = cursor.fetchone()
        if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
            is_pos_user = True
        else:
            # Check if user is POS for a master business that has this business as a child
            cursor.execute(
                """
                SELECT brm.role, brm.business_id 
                FROM business_role_management brm
                INNER JOIN businesses b ON b.business_id = brm.business_id
                WHERE brm.assigned_to = %s 
                  AND brm.status = 1 
                  AND b.level = 'master'
                  AND b.status = 1
                  AND EXISTS (
                      SELECT 1 FROM businesses child 
                      WHERE child.master = brm.business_id 
                      AND child.business_id = %s 
                      AND child.status = 1
                  )
                """,
                [user_id, business_id]
            )
            master_row = cursor.fetchone()
            if master_row and master_row[0] and master_row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                is_pos_user = True
                pos_master_business_id = master_row[1]

    # Check user access using the same logic as addProductItems
    if not is_pos_user:
        # Get user's business mapping
        user_mapping = BusinessMapping.objects.filter(user__user_id=user_id, status=True).select_related('business').first()
        
        if not user_mapping:
            return Response({"error": "User does not have access to any business"}, status=status.HTTP_403_FORBIDDEN)
        
        # Get the user's mapped business
        user_business = user_mapping.business
        
        # Determine if user has access to the requested business
        has_access = False
        
        # Check if user's business matches the requested business
        if user_business.business_id == business_id:
            has_access = True
        # Check if user's business is the master of the requested business
        elif business.master and user_business.business_id == business.master:
            has_access = True
        # Check if requested business is the master of user's business
        elif user_business.master and user_business.master == business_id:
            has_access = True
        
        if not has_access:
            return Response({"error": "User does not have access to this business"}, status=status.HTTP_403_FORBIDDEN)

    # Build query - return items from the REQUESTED business only
    # Frontend will make separate requests for each business if needed
    qs = MenuItems.objects.filter(business_id=business)

    if search:
        qs = qs.filter(item_name__icontains=search)
    if category:
        qs = qs.filter(item_category__iexact=category)
    if is_active is not None:
        val = str(is_active).lower()
        if val in ('1', 'true', 'yes'):
            qs = qs.filter(is_active=True)
        elif val in ('0', 'false', 'no'):
            qs = qs.filter(is_active=False)

    total = qs.count()
    items = list(qs.order_by('item_name')[offset:offset+limit])
    data = MenuItemsSerializer(items, many=True, context={"request": request}).data

    return Response({
        "items": data,
        "count": total,
        "limit": limit,
        "offset": offset
    }, status=status.HTTP_200_OK)

@api_view(['GET'])
def list_grocery_products_owner(request):
    user_id = request.query_params.get('user_id') or request.query_params.get('userID')
    business_id = request.query_params.get('business_id')
    q = request.query_params.get('q') or request.query_params.get('search')
    category_id = request.query_params.get('category_id')
    include_variants = str(request.query_params.get('include_variants', '0')).lower() in ('1', 'true', 'yes')
    try:
        limit = int(request.query_params.get('limit', 20))
        offset = int(request.query_params.get('offset', 0))
        if limit > 100:
            limit = 100
        if limit < 1:
            limit = 20
        if offset < 0:
            offset = 0
    except ValueError:
        return Response({"error": "Invalid limit/offset"}, status=status.HTTP_400_BAD_REQUEST)

    if not user_id or not business_id:
        return Response({"error": "user_id and business_id are required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        business = Business.objects.get(business_id=business_id, status=True)
    except Business.DoesNotExist:
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

    # Check if user is a POS/KOT counter user
    is_pos_user = False
    pos_master_business_id = None
    with connection.cursor() as cursor:
        # First check if user is POS for the specific business_id
        cursor.execute(
            """
            SELECT role, business_id FROM business_role_management
            WHERE assigned_to = %s AND business_id = %s AND status = 1
            """,
            [user_id, business_id]
        )
        row = cursor.fetchone()
        if row and row[0] and row[0].upper() in ['POS', 'KOT', 'COUNTER']:
            is_pos_user = True
        else:
            # Check if user is POS for a master business that has this business as a child
            cursor.execute(
                """
                SELECT brm.role, brm.business_id 
                FROM business_role_management brm
                INNER JOIN businesses b ON b.business_id = brm.business_id
                WHERE brm.assigned_to = %s 
                  AND brm.status = 1 
                  AND b.level = 'master'
                  AND b.status = 1
                  AND EXISTS (
                      SELECT 1 FROM businesses child 
                      WHERE child.master = brm.business_id 
                      AND child.business_id = %s 
                      AND child.status = 1
                  )
                """,
                [user_id, business_id]
            )
            master_row = cursor.fetchone()
            if master_row and master_row[0] and master_row[0].upper() in ['POS', 'KOT', 'COUNTER']:
                is_pos_user = True
                pos_master_business_id = master_row[1]

    # Check user access using the same logic as addProductItems and list_menu_items
    if not is_pos_user:
        # Get user's business mapping
        user_mapping = BusinessMapping.objects.filter(user__user_id=user_id, status=True).select_related('business').first()
        
        if not user_mapping:
            return Response({"error": "User does not have access to any business"}, status=status.HTTP_403_FORBIDDEN)
        
        # Get the user's mapped business
        user_business = user_mapping.business
        
        # Determine if user has access to the requested business
        has_access = False
        
        # Check if user's business matches the requested business
        if user_business.business_id == business_id:
            has_access = True
        # Check if user's business is the master of the requested business
        elif business.master and user_business.business_id == business.master:
            has_access = True
        # Check if requested business is the master of user's business
        elif user_business.master and user_business.master == business_id:
            has_access = True
        
        if not has_access:
            return Response({"error": "User does not have access to this business"}, status=status.HTTP_403_FORBIDDEN)

    bt = (business.businessType or '').strip().upper()
    if bt == 'R08':
        qs = FashionProduct.objects.select_related('category', 'business_id').filter(business_id=business)
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(brand__icontains=q))
        if category_id:
            qs = qs.filter(category_id=category_id)

        qs = qs.order_by('name')
        total = qs.count()
        page = list(qs[offset:offset+limit])

        if include_variants:
            from django.db.models import Prefetch
            variants_qs = FashionProductVariant.objects.all()
            page = list(
                FashionProduct.objects.select_related('category', 'business_id')
                .prefetch_related(Prefetch('variants', queryset=variants_qs))
                .filter(pk__in=[p.pk for p in page])
                .order_by('name')
            )
            ser = FashionProductWithVariantsSerializer(page, many=True, context={"request": request})
        else:
            ser = FashionProductSerializer(page, many=True, context={"request": request})

        return Response({
            "items": ser.data,
            "count": total,
            "limit": limit,
            "offset": offset
        }, status=status.HTTP_200_OK)

    # Build query - return products from the REQUESTED business only
    # Frontend will make separate requests for each business if needed
    qs = GroceriesProducts.objects.select_related('business').filter(business=business)
    if q:
        qs = qs.filter(Q(product_name__icontains=q) | Q(brand_name__icontains=q))
    if category_id:
        qs = qs.filter(category_id=category_id)

    qs = qs.order_by('product_name')
    total = qs.count()
    page = list(qs[offset:offset+limit])

    if include_variants:
        # Prefetch variants for serializer efficiency
        # Include ALL variants (both active and inactive) for owner/admin view
        from django.db.models import Prefetch
        variants_qs = GroceriesProductVariants.objects.all()
        page = list(
            GroceriesProducts.objects.select_related('business')
            .prefetch_related(Prefetch('groceriesproductvariants_set', queryset=variants_qs))
            .filter(pk__in=[p.pk for p in page])
            .order_by('product_name')
        )
        ser = GroceriesProductWithPricingSerializer(page, many=True, context={"request": request})
    else:
        ser = GroceriesProductsSerializer(page, many=True, context={"request": request})

    return Response({
        "items": ser.data,
        "count": total,
        "limit": limit,
        "offset": offset
    }, status=status.HTTP_200_OK)


@api_view(['GET', 'POST'])
def groceries_custom_designs_owner(request):
    business_id = request.query_params.get('business_id')
    product_id = request.query_params.get('product_id') or request.query_params.get('item_id')

    if not business_id or not product_id:
        return Response({
            "error": "business_id and product_id are required"
        }, status=status.HTTP_400_BAD_REQUEST)

    # Validate business exists
    try:
        business = Business.objects.get(business_id=business_id, status=True)
    except Business.DoesNotExist:
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

    # Validate product access
    try:
        grocery_product = GroceriesProducts.objects.select_related('business').get(product_id=product_id)
    except GroceriesProducts.DoesNotExist:
        return Response({"error": "Invalid product_id"}, status=status.HTTP_404_NOT_FOUND)

    is_valid, error_response = _validate_product_access(
        None, grocery_product, True,
        business_id, False, [business_id]
    )
    if not is_valid:
        return error_response

    def _serialize_design_row(r):
        return {
            "id": int(r[0]),
            "business_id": str(r[1]),
            "product_id": int(r[2]),
            "name": r[3],
            "design_type": r[4],
            "price_delta": float(r[5]) if r[5] is not None else 0.0,
            "asset_url": r[6],
            "max_chars": int(r[7]) if r[7] is not None else None,
            "per_char_price": float(r[8]) if r[8] is not None else None,
            "flat_price": float(r[9]) if r[9] is not None else None,
            "base_price": float(r[10]) if r[10] is not None else None,
            "is_active": bool(r[11]) if r[11] is not None else True,
            "position": int(r[12]) if r[12] is not None else 0,
            "created_at": r[13].isoformat() if r[13] is not None else None,
            "updated_at": r[14].isoformat() if r[14] is not None else None,
        }

    if request.method == 'GET':
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, business_id, product_id, name, design_type, price_delta, asset_url,
                       max_chars, per_char_price, flat_price, base_price, is_active, position,
                       created_at, updated_at
                FROM Groceries_CustomDesigns
                WHERE business_id = %s AND product_id = %s
                ORDER BY position ASC, id ASC
                """,
                [business_id, product_id]
            )
            rows = cursor.fetchall()

        designs = [_serialize_design_row(r) for r in rows]
        return Response({
            "success": True,
            "business_id": str(business_id),
            "product_id": int(product_id),
            "designs": designs,
            "total": len(designs)
        }, status=status.HTTP_200_OK)

    # POST (create)
    payload = request.data or {}

    name = payload.get('name')
    design_type = payload.get('design_type')
    if not name or not str(name).strip():
        return Response({"error": "name is required"}, status=status.HTTP_400_BAD_REQUEST)
    if not design_type or not str(design_type).strip():
        return Response({"error": "design_type is required"}, status=status.HTTP_400_BAD_REQUEST)

    allowed_types = {'sticker', 'text', 'drawing', 'user_upload'}
    design_type = str(design_type).strip()
    if design_type not in allowed_types:
        return Response({
            "error": "Invalid design_type",
            "allowed": sorted(list(allowed_types))
        }, status=status.HTTP_400_BAD_REQUEST)

    def to_decimal_or_none(v, default=None):
        if v in [None, '', 'null']:
            return default
        try:
            return Decimal(str(v))
        except Exception:
            return default

    def to_int_or_none(v, default=None):
        if v in [None, '', 'null']:
            return default
        try:
            return int(v)
        except Exception:
            return default

    def to_bool_default(v, default=False):
        if v in [None, '', 'null']:
            return default
        if isinstance(v, bool):
            return v
        try:
            return str(v).strip().lower() in ('1', 'true', 'yes', 'y')
        except Exception:
            return default

    price_delta = to_decimal_or_none(payload.get('price_delta'), default=Decimal('0.00'))
    asset_url = payload.get('asset_url')
    max_chars = to_int_or_none(payload.get('max_chars'))
    per_char_price = to_decimal_or_none(payload.get('per_char_price'))
    flat_price = to_decimal_or_none(payload.get('flat_price'))
    base_price = to_decimal_or_none(payload.get('base_price'))
    is_active = to_bool_default(payload.get('is_active'), default=True)
    position = to_int_or_none(payload.get('position'), default=0)

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO Groceries_CustomDesigns
              (business_id, product_id, name, design_type, price_delta, asset_url,
               max_chars, per_char_price, flat_price, base_price, is_active, position)
            VALUES
              (%s, %s, %s, %s, %s, %s,
               %s, %s, %s, %s, %s, %s)
            """,
            [
                business_id, int(product_id), str(name).strip(), design_type,
                price_delta, asset_url,
                max_chars, per_char_price, flat_price, base_price,
                1 if is_active else 0, position
            ]
        )
        new_id = cursor.lastrowid

        cursor.execute(
            """
            SELECT id, business_id, product_id, name, design_type, price_delta, asset_url,
                   max_chars, per_char_price, flat_price, base_price, is_active, position,
                   created_at, updated_at
            FROM Groceries_CustomDesigns
            WHERE id = %s AND business_id = %s AND product_id = %s
            LIMIT 1
            """,
            [new_id, business_id, product_id]
        )
        row = cursor.fetchone()

    return Response({
        "success": True,
        "message": "Design created successfully",
        "design": _serialize_design_row(row) if row else {"id": new_id}
    }, status=status.HTTP_201_CREATED)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
def groceries_custom_design_detail_owner(request, design_id):
    business_id = request.query_params.get('business_id')
    product_id = request.query_params.get('product_id') or request.query_params.get('item_id')

    if not business_id or not product_id:
        return Response({
            "error": "business_id and product_id are required"
        }, status=status.HTTP_400_BAD_REQUEST)

    # Validate business exists
    try:
        business = Business.objects.get(business_id=business_id, status=True)
    except Business.DoesNotExist:
        return Response({"error": "Invalid business_id"}, status=status.HTTP_404_NOT_FOUND)

    # Validate product access
    try:
        grocery_product = GroceriesProducts.objects.select_related('business').get(product_id=product_id)
    except GroceriesProducts.DoesNotExist:
        return Response({"error": "Invalid product_id"}, status=status.HTTP_404_NOT_FOUND)

    is_valid, error_response = _validate_product_access(
        None, grocery_product, True,
        business_id, False, [business_id]
    )
    if not is_valid:
        return error_response

    def _serialize_design_row(r):
        return {
            "id": int(r[0]),
            "business_id": str(r[1]),
            "product_id": int(r[2]),
            "name": r[3],
            "design_type": r[4],
            "price_delta": float(r[5]) if r[5] is not None else 0.0,
            "asset_url": r[6],
            "max_chars": int(r[7]) if r[7] is not None else None,
            "per_char_price": float(r[8]) if r[8] is not None else None,
            "flat_price": float(r[9]) if r[9] is not None else None,
            "base_price": float(r[10]) if r[10] is not None else None,
            "is_active": bool(r[11]) if r[11] is not None else True,
            "position": int(r[12]) if r[12] is not None else 0,
            "created_at": r[13].isoformat() if r[13] is not None else None,
            "updated_at": r[14].isoformat() if r[14] is not None else None,
        }

    def to_decimal_or_none(v, default=None):
        if v in [None, '', 'null']:
            return default
        try:
            return Decimal(str(v))
        except Exception:
            return default

    def to_int_or_none(v, default=None):
        if v in [None, '', 'null']:
            return default
        try:
            return int(v)
        except Exception:
            return default

    def to_bool_or_none(v):
        if v in [None, '', 'null']:
            return None
        if isinstance(v, bool):
            return v
        try:
            return str(v).strip().lower() in ('1', 'true', 'yes', 'y')
        except Exception:
            return None

    # Get current
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT id, business_id, product_id, name, design_type, price_delta, asset_url,
                   max_chars, per_char_price, flat_price, base_price, is_active, position,
                   created_at, updated_at
            FROM Groceries_CustomDesigns
            WHERE id = %s AND business_id = %s AND product_id = %s
            LIMIT 1
            """,
            [design_id, business_id, product_id]
        )
        current = cursor.fetchone()

    if not current:
        return Response({"error": "Design not found"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        return Response({
            "success": True,
            "design": _serialize_design_row(current)
        }, status=status.HTTP_200_OK)

    if request.method == 'DELETE':
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM Groceries_CustomDesigns WHERE id = %s AND business_id = %s AND product_id = %s",
                [design_id, business_id, product_id]
            )
        return Response({
            "success": True,
            "message": "Design deleted successfully",
            "id": int(design_id)
        }, status=status.HTTP_200_OK)

    payload = request.data or {}
    allowed_types = {'sticker', 'text', 'drawing', 'user_upload'}

    update_map = {}
    if 'name' in payload:
        if not payload.get('name') or not str(payload.get('name')).strip():
            return Response({"error": "name cannot be empty"}, status=status.HTTP_400_BAD_REQUEST)
        update_map['name'] = str(payload.get('name')).strip()
    if 'design_type' in payload:
        dt = str(payload.get('design_type') or '').strip()
        if dt not in allowed_types:
            return Response({
                "error": "Invalid design_type",
                "allowed": sorted(list(allowed_types))
            }, status=status.HTTP_400_BAD_REQUEST)
        update_map['design_type'] = dt

    if 'price_delta' in payload:
        update_map['price_delta'] = to_decimal_or_none(payload.get('price_delta'), default=Decimal('0.00'))
    if 'asset_url' in payload:
        update_map['asset_url'] = payload.get('asset_url')
    if 'max_chars' in payload:
        update_map['max_chars'] = to_int_or_none(payload.get('max_chars'))
    if 'per_char_price' in payload:
        update_map['per_char_price'] = to_decimal_or_none(payload.get('per_char_price'))
    if 'flat_price' in payload:
        update_map['flat_price'] = to_decimal_or_none(payload.get('flat_price'))
    if 'base_price' in payload:
        update_map['base_price'] = to_decimal_or_none(payload.get('base_price'))
    if 'is_active' in payload:
        b = to_bool_or_none(payload.get('is_active'))
        if b is not None:
            update_map['is_active'] = 1 if b else 0
        else:
            return Response({
                "error": "Invalid is_active value. Expected boolean (true/false or 1/0)."
            }, status=status.HTTP_400_BAD_REQUEST)
    if 'position' in payload:
        update_map['position'] = to_int_or_none(payload.get('position'), default=0)

    if not update_map:
        return Response({
            "success": True,
            "message": "No changes",
            "design": _serialize_design_row(current)
        }, status=status.HTTP_200_OK)

    set_parts = []
    values = []
    for k, v in update_map.items():
        set_parts.append(f"{k} = %s")
        values.append(v)
    values.extend([design_id, business_id, product_id])

    with connection.cursor() as cursor:
        cursor.execute(
            f"UPDATE Groceries_CustomDesigns SET {', '.join(set_parts)}, updated_at = NOW() WHERE id = %s AND business_id = %s AND product_id = %s",
            values
        )
        cursor.execute(
            """
            SELECT id, business_id, product_id, name, design_type, price_delta, asset_url,
                   max_chars, per_char_price, flat_price, base_price, is_active, position,
                   created_at, updated_at
            FROM Groceries_CustomDesigns
            WHERE id = %s AND business_id = %s AND product_id = %s
            LIMIT 1
            """,
            [design_id, business_id, product_id]
        )
        updated = cursor.fetchone()

    return Response({
        "success": True,
        "message": "Design updated successfully",
        "design": _serialize_design_row(updated) if updated else _serialize_design_row(current)
    }, status=status.HTTP_200_OK)


# ==================== COUNTRY, STATE, DISTRICT, TALUK, PINCODE APIS ====================

@api_view(['GET'])
def get_countries_with_states(request):
    """
    Get all countries with their states, districts, taluks, and pincodes
    Response format:
    {
        "countries": [
            {
                "country": "India",
                "states": [
                    {
                        "state": "Andhra Pradesh",
                        "districts": [
                            {
                                "district": "Alluri Sitharama Raju",
                                "taluks": [
                                    {
                                        "taluk": "Addateegala",
                                        "pincode": "533428",
                                        "status": 1
                                    }
                                ]
                            }
                        ]
                    }
                ]
            }
        ]
    }
    """
    try:
        # Get all data ordered by country, state, district, taluk
        records = CountryandStates.objects.all().order_by('country', 'state', 'district', 'taluk')
        
        countries_data = {}
        
        for record in records:
            country = record.country
            state = record.state
            district = record.district
            
            # Initialize country if not exists
            if country not in countries_data:
                countries_data[country] = {
                    'country': country,
                    'states': {}
                }
            
            # Initialize state if not exists
            if state not in countries_data[country]['states']:
                countries_data[country]['states'][state] = {
                    'state': state,
                    'districts': {}
                }
            
            # Initialize district if not exists
            if district not in countries_data[country]['states'][state]['districts']:
                countries_data[country]['states'][state]['districts'][district] = {
                    'district': district,
                    'taluks': []
                }
            
            # Add taluk data
            taluk_data = {
                'taluk': record.taluk,
                'pincode': record.pincode,
                'status': record.status
            }
            countries_data[country]['states'][state]['districts'][district]['taluks'].append(taluk_data)
        
        # Convert to list format
        result = {
            'countries': []
        }
        
        for country_data in countries_data.values():
            country_data['states'] = list(country_data['states'].values())
            for state_data in country_data['states']:
                state_data['districts'] = list(state_data['districts'].values())
            result['countries'].append(country_data)
        
        return Response(result, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response(
            {'error': f'An error occurred: {str(e)}'}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_states_by_country(request, country):
    """Get all states for a specific country"""
    try:
        states = CountryandStates.objects.filter(country__iexact=country).values_list('state', flat=True).distinct()
        return Response({
            'country': country,
            'states': list(states)
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response(
            {'error': f'An error occurred: {str(e)}'}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_districts_by_state(request, country, state):
    """Get all districts for a specific state in a country"""
    try:
        districts = CountryandStates.objects.filter(
            country__iexact=country, 
            state__iexact=state
        ).values_list('district', flat=True).distinct()
        return Response({
            'country': country,
            'state': state,
            'districts': list(districts)
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response(
            {'error': f'An error occurred: {str(e)}'}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_taluks_by_district(request, country, state, district):
    """Get all taluks with pincodes and status for a specific district"""
    try:
        records = CountryandStates.objects.filter(
            country__iexact=country,
            state__iexact=state,
            district__iexact=district
        ).values('taluk', 'pincode', 'status').order_by('taluk')
        
        taluks = []
        for record in records:
            taluks.append({
                'taluk': record['taluk'],
                'pincode': record['pincode'],
                'status': record['status']
            })
        
        return Response({
            'country': country,
            'state': state,
            'district': district,
            'taluks': taluks
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response(
            {'error': f'An error occurred: {str(e)}'}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_pincodes_by_taluk(request, country, state, district, taluk):
    """Get pincodes and status for a specific taluk"""
    try:
        records = CountryandStates.objects.filter(
            country__iexact=country,
            state__iexact=state,
            district__iexact=district,
            taluk__iexact=taluk
        ).values('pincode', 'status')
        
        pincodes = []
        for record in records:
            pincodes.append({
                'pincode': record['pincode'],
                'status': record['status']
            })
        
        return Response({
            'country': country,
            'state': state,
            'district': district,
            'taluk': taluk,
            'pincodes': pincodes
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response(
            {'error': f'An error occurred: {str(e)}'}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_geographical_summary(request):
    """Get summary counts of countries, states, districts, taluks, and pincodes"""
    try:
        summary = {
            'countries': CountryandStates.objects.values('country').distinct().count(),
            'states': CountryandStates.objects.values('state').distinct().count(),
            'districts': CountryandStates.objects.values('district').distinct().count(),
            'taluks': CountryandStates.objects.values('taluk').distinct().count(),
            'pincodes': CountryandStates.objects.values('pincode').distinct().count(),
            'total_records': CountryandStates.objects.count(),
            'active_records': CountryandStates.objects.filter(status=1).count(),
            'inactive_records': CountryandStates.objects.filter(status=0).count()
        }
        
        return Response(summary, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response(
            {'error': f'An error occurred: {str(e)}'}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def search_geographical_data(request):
    """
    Search geographical data by any field
    Query parameters:
    - q: search query
    - field: search field (country, state, district, taluk, pincode)
    - status: filter by status (0, 1, or all)
    """
    try:
        search_query = request.GET.get('q', '')
        search_field = request.GET.get('field', 'all')
        status_filter = request.GET.get('status', 'all')
        
        if not search_query:
            return Response({'error': 'Search query is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Build base queryset
        queryset = CountryandStates.objects.all()
        
        # Apply status filter
        if status_filter != 'all':
            queryset = queryset.filter(status=int(status_filter))
        
        # Apply search filter
        if search_field == 'all':
            queryset = queryset.filter(
                Q(country__icontains=search_query) |
                Q(state__icontains=search_query) |
                Q(district__icontains=search_query) |
                Q(taluk__icontains=search_query) |
                Q(pincode__icontains=search_query)
            )
        else:
            filter_kwargs = {f'{search_field}__icontains': search_query}
            queryset = queryset.filter(**filter_kwargs)
        
        # Serialize results
        serializer = CountryandStatesSerializer(queryset[:100], many=True)  # Limit to 100 results
        
        return Response({
            'search_query': search_query,
            'search_field': search_field,
            'status_filter': status_filter,
            'total_results': queryset.count(),
            'results': serializer.data
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response(
            {'error': f'An error occurred: {str(e)}'}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

#Display Menu Items
@api_view(['POST'])
def ItemsViewBasedonBusinessID(request):
    if request.method == 'POST':
        business_id = request.query_params.get("business_id", None)
        business_type = request.query_params.get("type", None)

        if not business_type:
            return Response({"error": "businessType is required"}, status=status.HTTP_400_BAD_REQUEST)

        # Import Business model
        from kirazee_app.models import Business

        try:
            business = None
            if business_id:
                # Get business details with request context (include closed businesses)
                business = Business.objects.get(business_id=business_id)
                business_data = BusinessSerializer(business, context={'request': request}).data
                # Attach open/closed flag for UI
                business_data['is_business_open'] = bool(getattr(business, 'status', True))
                
                # Calculate business rating
                rating_data = calculate_business_rating(business_id)
                business_data.update(rating_data)
            else:
                return Response({"error": "business_id is required"}, status=status.HTTP_400_BAD_REQUEST)

            # Common pagination and filtering setup
            paginator = PageNumberPagination()
            paginator.page_size = 10  # Items per page
            
            # Get query parameters for filtering and ordering
            search = request.query_params.get('search', '')
            category = request.query_params.get('category')
            min_price = request.query_params.get('min_price')
            max_price = request.query_params.get('max_price')
            ordering = request.query_params.get('ordering', 'item_name')
            
            # For Restaurants (R02) → MenuItems 
            if business_type == "R02":
                # Start with base queryset
                items = MenuItems.objects.filter(is_active=True)
                if business_id:
                    items = items.filter(business_id=business_id)
                
                # Apply filters
                if search:
                    items = items.filter(item_name__icontains=search)
                if category:
                    items = items.filter(item_category=category)
                if min_price:
                    items = items.filter(selling_price__gte=min_price)
                if max_price:
                    items = items.filter(selling_price__lte=max_price)
                
                # Apply ordering
                items = items.order_by(ordering)
                
                # Paginate the queryset
                paginated_items = paginator.paginate_queryset(items, request)
                
                # Process items to include ratings with default value and offer metadata
                items_data = []
                for item in paginated_items:
                    item_data = MenuItemsSerializer(item, context={'request': request}).data
                    # Add default rating if not present
                    item_data['rating'] = 4.0  # Default rating
                    item_data['rating_count'] = 0  # Default rating count
                    # Add GST as separate field
                    item_data['gst'] = str(item.gst) if item.gst else "0.00"

                    # Add offer metadata based on original_cost and selling_price
                    try:
                        oc = Decimal(str(item_data.get('original_cost') or '0'))
                        sp = Decimal(str(item_data.get('selling_price') or '0'))
                    except Exception:
                        oc = Decimal('0')
                        sp = Decimal('0')

                    if oc > 0:
                        diff = oc - sp
                        if diff > 0:
                            percent = (diff / oc * Decimal(100))
                            percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                            diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                            if percent > Decimal('10'):
                                badge_text = f"{percent_display}% off"
                                badge_type = 'percent'
                            else:
                                badge_text = f"₹{diff_display} off"
                                badge_type = 'rupee'
                            item_data['diff_amount'] = str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
                            item_data['percent'] = str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))
                            item_data['percent_display'] = percent_display
                            item_data['diff_display'] = diff_display
                            item_data['badge_text'] = badge_text
                            item_data['badge_type'] = badge_type
                            item_data['is_featured_offer'] = False
                            # Keep a simple discount percentage for convenience
                            item_data['discount_percentage'] = percent_display
                        else:
                            item_data['diff_amount'] = "0.00"
                            item_data['percent'] = "0.0"
                            item_data['percent_display'] = 0
                            item_data['diff_display'] = 0
                            item_data['badge_text'] = None
                            item_data['badge_type'] = None
                            item_data['is_featured_offer'] = False
                            item_data['discount_percentage'] = 0
                    else:
                        item_data['diff_amount'] = "0.00"
                        item_data['percent'] = "0.0"
                        item_data['percent_display'] = 0
                        item_data['diff_display'] = 0
                        item_data['badge_text'] = None
                        item_data['badge_type'] = None
                        item_data['is_featured_offer'] = False
                        item_data['discount_percentage'] = 0

                    items_data.append(item_data)
                
                LIMIT_OFFERS = 6
                offer_qs = (
                    MenuItems.objects.filter(
                        is_active=True,
                        status=True,
                        business_id=business_id,
                        original_cost__isnull=False,
                        selling_price__isnull=False,
                        original_cost__gt=0,
                    )
                    .annotate(
                        diff_amount=ExpressionWrapper(
                            F('original_cost') - F('selling_price'),
                            output_field=DecimalField(max_digits=10, decimal_places=2),
                        )
                    )
                    .filter(diff_amount__gt=0)
                )
                candidates = list(
                    offer_qs.values(
                        'item_id', 'item_name', 'description', 'item_image', 'item_category',
                        'item_type', 'selling_price', 'original_cost', 'gst', 'charges', 'quantity'
                    )[:200]
                )
                processed = []
                for it in candidates:
                    try:
                        oc = Decimal(str(it.get('original_cost') or '0'))
                        sp = Decimal(str(it.get('selling_price') or '0'))
                    except InvalidOperation:
                        continue
                    if oc <= 0:
                        continue
                    diff = oc - sp
                    if diff <= 0:
                        continue
                    percent = (diff / oc * Decimal(100))
                    percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                    diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                    if percent > Decimal('10'):
                        badge_text = f"{percent_display}% off"
                        badge_type = 'percent'
                    else:
                        badge_text = f"₹{diff_display} off"
                        badge_type = 'rupee'
                    raw_image = it.get('item_image')
                    image_url = None
                    if raw_image:
                        s = str(raw_image)
                        if s.startswith('http://') or s.startswith('https://'):
                            image_url = s
                        else:
                            image_url = request.build_absolute_uri(f'/kirazee/{s}')
                    processed.append({
                        'item_id': it.get('item_id'),
                        'item_name': it.get('item_name'),
                        'item_image': image_url,
                        'selling_price': str(sp),
                        'original_cost': str(oc),
                        'diff_amount': str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)),
                        'percent': str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)),
                        'percent_display': percent_display,
                        'diff_display': diff_display,
                        'badge_text': badge_text,
                        'badge_type': badge_type,
                        'is_featured_offer': False,
                    })
                processed.sort(key=lambda x: (-float(x['percent']), float(x['selling_price']) if x['selling_price'] else 0))
                top_offers = processed[:LIMIT_OFFERS]
                
                # Return paginated response
                return paginator.get_paginated_response({
                    'business': business_data,
                    'is_business_open': bool(getattr(business, 'status', True)),
                    'top_offers': top_offers,
                    'items': items_data,
                    'total_items': items.count(),
                    'total_pages': paginator.page.paginator.num_pages,
                    'current_page': paginator.page.number,
                    'page_size': paginator.page_size
                })

            # For Groceries_Products Table (R01) → Groceries_Products table (using raw SQL for consistency)
            elif business_type == "R01":
                try:
                    # Build base query with filters
                    base_query = """
                        SELECT 
                            gp.product_id as item_id,
                            gp.product_name as item_name,
                            gp.description,
                            gp.main_image as item_image,
                            gc.category_name as item_category,
                            gc.parent_category_id as parent_category_id,
                            gcp.category_name as parent_category_name,
                            gp.sub_category as item_type,
                            COALESCE(gpv.selling_price, 0) as selling_price,
                            COALESCE(gpv.original_cost, 0) as original_cost,
                            gc.gst_rate as gst,
                            COALESCE(gpv.charges, 0) as charges,
                            COALESCE(gpv.stock, 0) as stock,
                            COALESCE(gpv.is_active, 1) as is_active,
                            COALESCE(gpv.is_active, 1) as status,
                            gp.rating,
                            gp.created_at,
                            gp.item_placed_at
                        FROM Groceries_Products gp
                        LEFT JOIN Groceries_Categories gc ON gp.category_id = gc.category_id
                        LEFT JOIN Groceries_Categories gcp ON gcp.category_id = gc.parent_category_id
                        LEFT JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id
                        WHERE 1=1
                    """
                    params = []
                    
                    # Add business_id filter
                    if business_id:
                        base_query += " AND gp.business_id = %s"
                        params.append(business_id)
                    
                    # Apply search filter
                    if search:
                        base_query += " AND gp.product_name LIKE %s"
                        params.append(f"%{search}%")
                    
                    # Apply category filter
                    if category:
                        base_query += " AND gc.category_name = %s"
                        params.append(category)
                    
                    # Apply price filters
                    if min_price or max_price:
                        return Response({"error": "Price filtering not supported for grocery products"}, status=status.HTTP_400_BAD_REQUEST)
                    
                    # Apply ordering
                    ordering_map = {
                        'product_name': 'item_name',
                        'selling_price': 'selling_price',
                        'created_at': 'created_at'
                    }
                    order_field = ordering_map.get(ordering.lstrip('-'), 'item_name')
                    if ordering.startswith('-'):
                        base_query += f" ORDER BY {order_field} DESC"
                    else:
                        base_query += f" ORDER BY {order_field} ASC"
                    
                    # Execute query to get items
                    with connection.cursor() as cursor:
                        cursor.execute(base_query, params)
                        rows = cursor.fetchall()
                    
                    LIMIT_OFFERS = 6
                    top_candidates = []
                    for row in rows:
                        try:
                            oc = Decimal(str(row[9] or '0'))
                            sp = Decimal(str(row[8] or '0'))
                        except InvalidOperation:
                            continue
                        if oc <= 0:
                            continue
                        diff = oc - sp
                        if diff <= 0:
                            continue
                        percent = (diff / oc * Decimal(100))
                        percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                        diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                        if percent > Decimal('10'):
                            badge_text = f"{percent_display}% off"
                            badge_type = 'percent'
                        else:
                            badge_text = f"₹{diff_display} off"
                            badge_type = 'rupee'
                        final_url = None
                        item_image = row[3]
                        if item_image:
                            raw_path = str(item_image or '').strip()
                            if raw_path.startswith('http://') or raw_path.startswith('https://'):
                                final_url = raw_path
                            else:
                                raw_path = raw_path.replace('/kirazee/media/media/', '/kirazee/media/')
                                raw_path = raw_path.replace('/media/media/', '/media/')
                                if raw_path.startswith('/kirazee/'):
                                    final_url = request.build_absolute_uri(raw_path)
                                elif raw_path.startswith('/media/'):
                                    final_url = request.build_absolute_uri(f'/kirazee{raw_path}')
                                elif raw_path.startswith('media/'):
                                    final_url = request.build_absolute_uri(f'/kirazee/{raw_path}')
                                else:
                                    final_url = request.build_absolute_uri(f'/kirazee/media/{raw_path.lstrip("/")}')
                        top_candidates.append({
                            'item_id': row[0],
                            'item_name': row[1],
                            'item_image': final_url,
                            'selling_price': str(sp),
                            'original_cost': str(oc),
                            'diff_amount': str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)),
                            'percent': str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)),
                            'percent_display': percent_display,
                            'diff_display': diff_display,
                            'badge_text': badge_text,
                            'badge_type': badge_type,
                            'is_featured_offer': False,
                            # Parent category metadata for offers as well
                            'item_category': row[4],
                            'parent_category_id': row[5],
                            'parent_category_name': row[6],
                            # Add missing GST and charges fields
                            'gst': str(row[10]) if row[10] else "0",
                            'charges': float(row[11]) if row[11] else 0,
                        })
                    top_candidates.sort(key=lambda x: (-float(x['percent']), float(x['selling_price']) if x['selling_price'] else 0))
                    top_offers = top_candidates[:LIMIT_OFFERS]
                    
                    # Convert to list of dictionaries for pagination
                    items_data = []
                    for row in rows:
                        item_dict = {
                            'item_id': row[0],
                            'item_name': row[1],
                            'description': row[2],
                            'item_image': row[3],
                            'item_category': row[4],
                            'parent_category_id': row[5],
                            'parent_category_name': row[6],
                            'item_type': row[7],
                            'selling_price': float(row[8]) if row[8] else 0,
                            'original_cost': float(row[9]) if row[9] is not None else None,
                            'gst': str(row[10]) if row[10] else "0",
                            'charges': float(row[11]) if row[11] else 0,
                            'stock': row[12] or 0,
                            'is_active': bool(row[13]),
                            'status': bool(row[14]),
                            'rating': float(row[15]) if row[15] else 4.0,
                            'item_placed_at': row[17],
                            'rating_count': 0
                        }
                        
                        # Process item_image for R01 - remove base URL if present
                        if item_dict['item_image']:
                            item_image = item_dict['item_image']
                            # If it contains a full URL, extract just the media path
                            if 'http' in item_image:
                                # Find the media path
                                media_index = item_image.find('/media/')
                                if media_index != -1:
                                    item_dict['item_image'] = item_image[media_index:]
                                else:
                                    # Fallback: find /kirazee/media/
                                    kirazee_media_index = item_image.find('/kirazee/media')
                                    if kirazee_media_index != -1:
                                        item_dict['item_image'] = item_image[kirazee_media_index + 8:]  # Remove /kirazee
                        else:
                            item_dict['item_image'] = None
                        items_data.append(item_dict)
                    
                    # Paginate the results
                    paginator = PageNumberPagination()
                    paginator.page_size = 10
                    
                    # Set the page number
                    page = request.query_params.get('page', 1)
                    try:
                        page = int(page)
                        if page < 1:
                            page = 1
                    except (ValueError, TypeError):
                        page = 1
                    
                    # Manual pagination
                    start_index = (page - 1) * paginator.page_size
                    end_index = start_index + paginator.page_size
                    paginated_items = items_data[start_index:end_index]
                    
                    # Add image URLs, ratings and offer metadata
                    for item in paginated_items:
                        # Add image URL
                        if item.get('item_image'):
                            raw_path = str(item.get('item_image') or '').strip()
                            # If already absolute, keep as-is
                            if raw_path.startswith('http://') or raw_path.startswith('https://'):
                                final_url = raw_path
                            else:
                                # Normalize duplicate media segments
                                raw_path = raw_path.replace('/kirazee/media/media/', '/kirazee/media/')
                                raw_path = raw_path.replace('/media/media/', '/media/')
                                if raw_path.startswith('/kirazee/'):
                                    final_url = request.build_absolute_uri(raw_path)
                                elif raw_path.startswith('/media/'):
                                    final_url = request.build_absolute_uri(f'/kirazee{raw_path}')
                                elif raw_path.startswith('media/'):
                                    final_url = request.build_absolute_uri(f'/kirazee/{raw_path}')
                                else:
                                    # Treat as relative under media root
                                    final_url = request.build_absolute_uri(f'/kirazee/media/{raw_path.lstrip("/")}')
                            item['item_image'] = final_url
                        else:
                            item['item_image'] = None

                        # Add offer metadata based on original_cost and selling_price
                        try:
                            oc = Decimal(str(item.get('original_cost') if item.get('original_cost') is not None else '0'))
                            sp = Decimal(str(item.get('selling_price') if item.get('selling_price') is not None else '0'))
                        except Exception:
                            oc = Decimal('0')
                            sp = Decimal('0')

                        if oc > 0:
                            diff = oc - sp
                            if diff > 0:
                                percent = (diff / oc * Decimal(100))
                                percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                                diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                                if percent > Decimal('10'):
                                    badge_text = f"{percent_display}% off"
                                    badge_type = 'percent'
                                else:
                                    badge_text = f"₹{diff_display} off"
                                    badge_type = 'rupee'
                                item['diff_amount'] = str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
                                item['percent'] = str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))
                                item['percent_display'] = percent_display
                                item['diff_display'] = diff_display
                                item['badge_text'] = badge_text
                                item['badge_type'] = badge_type
                                item['is_featured_offer'] = False
                                item['discount_percentage'] = percent_display
                            else:
                                item['diff_amount'] = "0.00"
                                item['percent'] = "0.0"
                                item['percent_display'] = 0
                                item['diff_display'] = 0
                                item['badge_text'] = None
                                item['badge_type'] = None
                                item['is_featured_offer'] = False
                                item['discount_percentage'] = 0
                        else:
                            item['diff_amount'] = "0.00"
                            item['percent'] = "0.0"
                            item['percent_display'] = 0
                            item['diff_display'] = 0
                            item['badge_text'] = None
                            item['badge_type'] = None
                            item['is_featured_offer'] = False
                            item['discount_percentage'] = 0
                    
                    # Calculate pagination metadata
                    total_items = len(items_data)
                    total_pages = (total_items + paginator.page_size - 1) // paginator.page_size
                    
                    # Return paginated response
                    response_data = {
                        'business': business_data,
                        'is_business_open': bool(getattr(business, 'status', True)),
                        'top_offers': top_offers,
                        'items': paginated_items,
                        'total_items': total_items,
                        'total_pages': total_pages,
                        'current_page': page,
                        'page_size': paginator.page_size,
                        'next': page + 1 if page < total_pages else None,
                        'previous': page - 1 if page > 1 else None
                    }
                    return Response(response_data, status=status.HTTP_200_OK)
                    
                except Exception as e:
                    error_trace = traceback.format_exc()
                    error_response = {
                        "error": "An error occurred while processing your request",
                        "details": str(e)
                    }
                    if settings.DEBUG:
                        error_response["trace"] = error_trace
                    return Response(error_response, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            else:
                return Response({"error": "Invalid businessType"}, status=status.HTTP_400_BAD_REQUEST)

        except Business.DoesNotExist:
            return Response({"error": "Business not found"}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
