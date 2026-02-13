from django.db import connection
from rest_framework.decorators import api_view
from rest_framework.response import Response
from django.http import JsonResponse
import datetime, json
from rest_framework import status
from django.utils.timezone import now
from .serializers import (BusinessSerializer, MenuItemsSerializer, productItemsSerializer, 
                         BusinessnearbySerializer, SearchResultSerializer, BusinessSearchSerializer, 
                         MenuItemSearchSerializer, ProductItemSearchSerializer)
from kirazee_app.models import Business
from business.models import MenuItems, productItems, FashionProductVariant, FashionProduct
from .gro_models import GroceriesProducts, GroceriesProductVariants, GroceriesOrderItems
from .models import Orders, OrderItems
from django.db.models import Sum, Count, Max
from django.db.models import Q, Case, When, IntegerField
from django.db.models import Exists, OuterRef, F, Value
from django.db.models.functions import Lower
from .models import MenuCart
from geopy.distance import geodesic
import requests
import re
from django.db import models

# Top N most-ordered items for a user (optionally by business)
@api_view(['GET'])
def most_ordered_items(request):
    """
    List top N most ordered items for a user, optionally filtered by business_id.

    URL patterns:
    - GET /kirazee/consumer/most-ordered-items/?user_id=U123&business_id=B456&limit=10
    - GET /kirazee/consumer/most-ordered-items/?user_id=U123&limit=10

    Returns combined items across menu (R02), restaurant products (productItems), and groceries
    (Groceries_Products + Groceries_ProductVariants_1) with absolute image URLs and pricing.
    """
    user_id = request.query_params.get('user_id')
    business_id = request.query_params.get('business_id')
    try:
        limit = int(request.query_params.get('limit', 10))
    except Exception:
        limit = 10
    if limit > 50:
        limit = 50

    if not user_id:
        return Response({
            'error': 'user_id is required as query parameter'
        }, status=status.HTTP_400_BAD_REQUEST)

    def build_image_url(raw_path: str):
        try:
            if not raw_path:
                return None
            s = str(raw_path)
            if s.startswith('http://') or s.startswith('https://'):
                return s
            s = s.lstrip('/')
            # Build absolute using current host; existing APIs commonly prefix with /kirazee/
            return request.build_absolute_uri(f'/kirazee/{s}')
        except Exception:
            return None

    try:
        results = []
        with connection.cursor() as cursor:
            params = [user_id]
            where = "WHERE o.user_id = %s AND (o.status IS NULL OR o.status NOT IN ('cancelled','failed'))"
            if business_id:
                where += " AND o.business_id = %s"
                params.append(business_id)

            # Aggregate by canonical item id and include detail fields via MAX() to satisfy ONLY_FULL_GROUP_BY
            query = f"""
                SELECT 
                  bb.businessType AS business_type,
                  CASE 
                    WHEN oi.menu_item_id IS NOT NULL THEN 'menu'
                    WHEN bb.businessType = 'R01' THEN 'grocery'
                    WHEN bb.businessType = 'R08' THEN 'fashion'
                    ELSE 'product'
                  END AS item_kind,
                  CASE 
                    WHEN oi.menu_item_id IS NOT NULL THEN oi.menu_item_id
                    WHEN bb.businessType = 'R01' THEN COALESCE(gpv.product_id, oi.product_item_id)
                    WHEN bb.businessType = 'R08' THEN oi.product_item_id
                    ELSE oi.product_item_id
                  END AS canon_item_id,
                  o.business_id,
                  COUNT(*) AS order_count,
                  SUM(oi.quantity) AS total_quantity,
                  MAX(o.created_at) AS last_ordered_at,
                  MAX(oi.item_name_snapshot) AS snap_name,
                  MAX(oi.unit_price_snapshot) AS snap_price,
                  -- menu details
                  MAX(m.item_name) AS menu_name,
                  MAX(m.item_image) AS menu_image,
                  MAX(m.item_category) AS menu_category,
                  MAX(m.item_type) AS menu_type,
                  MAX(m.selling_price) AS menu_price,
                  MAX(m.original_cost) AS menu_original_cost,
                 -- product-like items (restaurant products) - table may not exist; use placeholders
                 NULL AS prod_name,
                 NULL AS prod_image,
                 NULL AS prod_category,
                 NULL AS prod_type,
                 NULL AS prod_price,
                 NULL AS prod_original_cost,
                 -- groceries
                 MAX(COALESCE(gp.product_name, gp2.product_name)) AS gro_name,
                 MAX(COALESCE(gp.main_image, gp2.main_image)) AS gro_image,
                 MAX(COALESCE(gp.sub_category, gp2.sub_category)) AS gro_category,
                 MAX(COALESCE(gp.is_organic, gp2.is_organic)) AS gro_is_organic,
                 MAX(COALESCE(gp.rating, gp2.rating)) AS gro_rating,
                 MAX(gpv.selling_price) AS gro_price,
                 MAX(fp.name) AS fash_name,
                 MAX(fp.main_image) AS fash_image,
                 MAX(ucf.category_name) AS fash_category,
                 MAX(fpv.selling_price) AS fash_price,
                 MAX(fpv.variant_id) AS fash_variant_id,
                 MAX(fpv.product_id) AS fash_product_id
                 FROM order_items oi
                 JOIN orders o ON o.order_id = oi.order_id
                 JOIN businesses bb ON bb.business_id = o.business_id
                 LEFT JOIN Groceries_ProductVariants_1 gpv ON bb.businessType = 'R01' AND gpv.variant_id = oi.product_item_id
                 LEFT JOIN Groceries_Products gp ON bb.businessType = 'R01' AND gp.product_id = gpv.product_id
                 LEFT JOIN Groceries_Products gp2 ON bb.businessType = 'R01' AND gp2.product_id = oi.product_item_id
                 LEFT JOIN fashion_product_variants fpv ON bb.businessType = 'R08' AND fpv.variant_id = oi.product_item_id AND fpv.is_active = 1
                 LEFT JOIN fashion_products fp ON bb.businessType = 'R08' AND fp.product_id = fpv.product_id AND fp.is_active = 1
                 LEFT JOIN universal_Categories ucf ON bb.businessType = 'R08' AND ucf.category_id = fp.category_id
                 LEFT JOIN menuItems m ON m.item_id = oi.menu_item_id
                 {where}
                 GROUP BY bb.businessType, item_kind, canon_item_id, o.business_id
                 ORDER BY order_count DESC, total_quantity DESC, last_ordered_at DESC
                 LIMIT %s
            """
            params.append(limit)
            cursor.execute(query, params)
            rows = cursor.fetchall()

        rank = 0
        for row in rows:
            (
                business_type, item_kind, canon_item_id, row_business_id, order_count, total_qty, last_ordered_at,
                snap_name, snap_price,
                menu_name, menu_image, menu_category, menu_type, menu_price, menu_original_cost,
                prod_name, prod_image, prod_category, prod_type, prod_price, prod_original_cost,
                gro_name, gro_image, gro_category, gro_is_organic, gro_rating, gro_price,
                fash_name, fash_image, fash_category, fash_price, fash_variant_id, fash_product_id
            ) = row

            variant_id_out = None
            product_id_out = None
            if item_kind == 'menu' or menu_name:
                source = 'menu'
                item_name = menu_name or snap_name
                image_url = build_image_url(menu_image)
                selling_price = (
                    float(menu_price) if menu_price is not None else (
                        float(snap_price) if snap_price is not None else 0.0
                    )
                )
                original_cost = float(menu_original_cost) if menu_original_cost is not None else None
                category = menu_category
                type_label = menu_type
            elif item_kind == 'fashion' or fash_name:
                source = 'fashion'
                item_name = fash_name or snap_name
                image_url = build_image_url(fash_image)
                selling_price = (
                    float(fash_price) if fash_price is not None else (
                        float(snap_price) if snap_price is not None else 0.0
                    )
                )
                original_cost = None
                category = fash_category
                type_label = None
                try:
                    variant_id_out = int(canon_item_id) if canon_item_id is not None else None
                except Exception:
                    variant_id_out = None
                try:
                    product_id_out = int(fash_product_id) if fash_product_id is not None else None
                except Exception:
                    product_id_out = None
            elif gro_name:
                source = 'grocery'
                item_name = gro_name or snap_name
                image_url = build_image_url(gro_image)
                selling_price = (
                    float(gro_price) if gro_price is not None else (
                        float(snap_price) if snap_price is not None else 0.0
                    )
                )
                original_cost = None
                category = gro_category
                type_label = None
            else:
                source = 'product'
                item_name = prod_name or snap_name
                image_url = build_image_url(prod_image) if prod_image else None
                selling_price = (
                    float(prod_price) if prod_price is not None else (
                        float(snap_price) if snap_price is not None else 0.0
                    )
                )
                original_cost = float(prod_original_cost) if prod_original_cost is not None else None
                category = prod_category
                type_label = prod_type

            rank += 1
            results.append({
                'rank': rank,
                'item_id': int(canon_item_id) if canon_item_id is not None else None,
                'variant_id': variant_id_out,
                'product_id': product_id_out,
                'business_id': row_business_id,
                'source': source,  # menu | product | grocery
                'item_name': item_name,
                'image_url': image_url,
                'category': category,
                'type': type_label,
                'selling_price': selling_price,
                'original_cost': original_cost,
                'is_organic': bool(gro_is_organic) if gro_is_organic is not None else None,
                'rating': float(gro_rating) if gro_rating is not None else None,
                'order_count': int(order_count) if order_count is not None else 0,
                'total_quantity': int(total_qty) if total_qty is not None else 0,
                'last_ordered_at': (last_ordered_at.isoformat() if hasattr(last_ordered_at, 'isoformat') and last_ordered_at else None)
            })

        return Response({
            'success': True,
            'user_id': user_id,
            'business_id': business_id,
            'limit': limit,
            'items': results,
            'total_items': len(results),
            'message': f"Found top {len(results)} most ordered items for user {user_id}{' at business ' + business_id if business_id else ''}"
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



#get near by businesses
@api_view(['GET'])
def nearby_businesses(request):
    """
    Get businesses within a specified radius of given coordinates, with sub-branches nested under their master branch
    """
    business_type = request.query_params.get('business_type')
    lat = request.query_params.get('lat')
    lng = request.query_params.get('lng')
    radius_km = float(request.query_params.get('radius', 5))  # Default 5km radius
    
    # Validate coordinates
    try:
        if not lat or not lng:
            return Response(
                {'error': 'Missing required parameters: lat and lng are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        user_lat = float(lat)
        user_lng = float(lng)
        user_location = (user_lat, user_lng)
        
    except (ValueError, TypeError) as e:
        return Response(
            {'error': 'Invalid coordinates', 'details': str(e)},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        # Get businesses with valid coordinates (include inactive for greyed-out cards)
        businesses = Business.objects.filter(
            paymentstatus=True,
            latitude__isnull=False,
            longitude__isnull=False,
            status__in=[0, 1]
        ).order_by('-created_at')
        
        if business_type:
            businesses = businesses.filter(businessType=business_type)
        
        # Filter for master branches or standalone businesses (no master)
        master_businesses = businesses.filter(
            models.Q(level='Master Level') | models.Q(master__isnull=True) | models.Q(master='')
        )
        
        # Calculate distance for each master business and filter by radius
        nearby_masters = []
        for business in master_businesses:
            try:
                business_lat = float(business.latitude)
                business_lng = float(business.longitude)
                business_location = (business_lat, business_lng)
                distance = geodesic(user_location, business_location).kilometers
                
                # Debug log
                print(f"Business: {business.businessName}, Distance: {distance}km, Coordinates: ({business_lat}, {business_lng})")
                
                if distance <= radius_km:
                    business.distance_km = round(distance, 2)
                    nearby_masters.append(business)
            except (TypeError, ValueError) as e:
                # Skip businesses with invalid coordinates
                print(f"Skipping business {business.business_id} due to invalid coordinates")
                continue
        
        # Sort by latest created
        nearby_masters.sort(key=lambda x: x.created_at, reverse=True)
        
        # Debug log
        print(f"Found {len(nearby_masters)} businesses within {radius_km}km radius")
        
        # Serialize the master branches with their sub-branches
        serializer = BusinessnearbySerializer(
            nearby_masters, 
            many=True, 
            context={'request': request}
        )
        
        return Response(serializer.data)
        
    except Exception as e:
        import traceback
        print(f"Error in nearby_businesses: {str(e)}\n{traceback.format_exc()}")
        return Response(
            {'error': 'An error occurred while processing your request'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def search(request):
    """
    Comprehensive search endpoint for businesses, menu items, and product items
    
    Query Parameters:
    - keyword: Search keyword (required)
    - type: Filter by type ('business', 'menu_item', 'product_item', 'all')
    - business_type: Filter by business type (R01, R02, etc.)
    - business_id: Filter by specific business ID
    - category: Filter by category
    - lat, lng: User location for distance calculation
    - radius: Search radius in km (default: 10)
    - min_price, max_price: Price range filter
    - sort_by: Sort results ('relevance', 'distance', 'price', 'rating')
    - limit: Maximum results per type (default: 20)
    """
    try:
        # Get query parameters
        keyword = request.query_params.get('keyword', '').strip()
        search_type = request.query_params.get('type', 'all').lower()
        business_type = request.query_params.get('business_type')
        business_id = request.query_params.get('business_id')
        category = request.query_params.get('category')
        latitude = request.query_params.get('lat')
        longitude = request.query_params.get('lng')
        radius_km = float(request.query_params.get('radius', 10))
        min_price = request.query_params.get('min_price')
        max_price = request.query_params.get('max_price')
        sort_by = request.query_params.get('sort_by', 'relevance')
        limit = int(request.query_params.get('limit', 20))
        
        if not keyword:
            return Response({
                'error': 'keyword parameter is required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Prepare user location for distance calculation
        user_location = None
        if latitude and longitude:
            try:
                user_location = (float(latitude), float(longitude))
            except (ValueError, TypeError):
                pass
        
        results = []
        
        # Search businesses
        if search_type in ['all', 'business']:
            businesses = search_businesses(keyword, business_type, category, user_location, radius_km, min_price, max_price, limit, business_id)
            for business in businesses:
                results.append({
                    'result_type': 'business',
                    'id': business.business_id,
                    'name': business.businessName,
                    'description': business.description or '',
                    'image_url': get_logo_url(business, request),
                    'business_id': business.business_id,
                    'business_name': business.businessName,
                    'business_type': business.businessType,
                    'category': business.businessCategory,
                    'price': None,
                    'rating': 4.0,
                    'distance_km': getattr(business, 'distance_km', None),
                    'is_available': business.status and business.is_verified,
                    'location': f"{business.city}, {business.state}" if business.city else business.address,
                    'relevance_score': getattr(business, 'relevance_score', 0)
                })
        
        # Search menu items
        if search_type in ['all', 'menu_item']:
            menu_items = search_menu_items(keyword, business_type, category, user_location, radius_km, min_price, max_price, limit, business_id)
            for item in menu_items:
                results.append({
                    'result_type': 'menu_item',
                    'id': str(item.item_id),
                    'name': item.item_name,
                    'description': item.description or '',
                    'image_url': get_item_image_url(item, request),
                    'business_id': item.business_id.business_id,
                    'business_name': item.business_id.businessName,
                    'business_type': item.business_id.businessType,
                    'category': item.item_category,
                    'item_type': item.item_type,
                    'size_label': item.size_label,
                    'sku': item.sku,
                    'preparation_time': item.preparation_time,
                    'price': float(item.selling_price) if item.selling_price else None,
                    'rating': float(item.rating) if hasattr(item, 'rating') and item.rating else 4.0,
                    'distance_km': getattr(item, 'distance_km', None),
                    'is_available': item.is_active and item.status,
                    'location': f"{item.business_id.city}, {item.business_id.state}" if item.business_id.city else item.business_id.address,
                    'relevance_score': getattr(item, 'relevance_score', 0)
                })
        
        # Search product items
        if search_type in ['all', 'product_item']:
            product_items = search_product_items(keyword, business_type, category, user_location, radius_km, min_price, max_price, limit, business_id)
            for item in product_items:
                # Handle R01 (Grocery) products differently
                if business_type == 'R01':
                    # For R01, item is a GroceriesProducts object
                    results.append({
                        'result_type': 'product_item',
                        'id': str(item.product_id),
                        'name': item.product_name,
                        'description': item.description or '',
                        'image_url': request.build_absolute_uri(f'/kirazee/{item.main_image}') if item.main_image else None,
                        'business_id': item.business.business_id,
                        'business_name': item.business.businessName,
                        'business_type': business_type,
                        'category': item.category.category_name if item.category else None,
                        'sub_category': item.sub_category,
                        'brand_name': item.brand_name,
                        'is_organic': item.is_organic,
                        'is_customizable': item.is_customizable,
                        'price': None,  # Price comes from variants
                        'rating': float(item.rating) if hasattr(item, 'rating') and item.rating else 4.0,
                        'distance_km': getattr(item, 'distance_km', None),
                        'is_available': item.is_visible,
                        'location': f"{item.business.city}, {item.business.state}" if item.business.city else item.business.address,
                        'relevance_score': getattr(item, 'relevance_score', 0)
                    })
                else:
                    # For other business types, item is a productItems object
                    results.append({
                        'result_type': 'product_item',
                        'id': str(item.item_id),
                        'name': item.item_name,
                        'description': item.description or '',
                        'image_url': get_item_image_url(item, request),
                        'business_id': item.business_id.business_id,
                        'business_name': item.business_id.businessName,
                        'business_type': item.business_id.businessType,
                        'category': item.item_category,
                        'material': item.material,
                        'color': item.color,
                        'size': item.size,
                        'weight': item.weight,
                        'unit': item.unit,
                        'stock': item.stock,
                        'price': float(item.selling_price) if item.selling_price else None,
                        'rating': float(item.rating) if hasattr(item, 'rating') and item.rating else 4.0,
                        'distance_km': getattr(item, 'distance_km', None),
                        'is_available': item.is_active and item.status and (item.stock > 0 if item.stock is not None else True),
                        'location': f"{item.business_id.city}, {item.business_id.state}" if item.business_id.city else item.business_id.address,
                        'relevance_score': getattr(item, 'relevance_score', 0)
                    })

        if search_type in ['all', 'fashion_item', 'product_item']:
            fashion_items = search_fashion_items(keyword, business_type, category, user_location, radius_km, min_price, max_price, limit, business_id)
            for v in fashion_items:
                product = getattr(v, 'product', None)
                business_obj = getattr(v, 'business_id', None)
                results.append({
                    'result_type': 'fashion_item',
                    'id': str(getattr(v, 'variant_id', None)),
                    'name': getattr(product, 'name', None),
                    'description': getattr(product, 'description', '') or '',
                    'image_url': build_absolute_media_url(request, getattr(product, 'main_image', None)),
                    'business_id': getattr(business_obj, 'business_id', None),
                    'business_name': getattr(business_obj, 'businessName', None),
                    'business_type': getattr(business_obj, 'businessType', None),
                    'category': getattr(getattr(product, 'category', None), 'category_name', None),
                    'price': float(getattr(v, 'selling_price', 0) or 0),
                    'rating': float(getattr(product, 'rating', 4.0) or 4.0),
                    'distance_km': getattr(v, 'distance_km', None),
                    'is_available': bool(getattr(v, 'is_active', True)) and (int(getattr(v, 'stock', 0) or 0) > 0 or int(getattr(v, 'stock_qty', 0) or 0) > 0),
                    'location': f"{getattr(business_obj, 'city', None)}, {getattr(business_obj, 'state', None)}" if getattr(business_obj, 'city', None) else getattr(business_obj, 'address', None),
                    'product_id': getattr(product, 'product_id', None),
                    'variant_id': getattr(v, 'variant_id', None),
                    'size': getattr(v, 'size', None),
                    'color': getattr(v, 'color', None),
                    'material': getattr(v, 'material', None),
                    'gender': getattr(v, 'gender', None),
                    'sku': getattr(v, 'sku', None),
                    'barcode': getattr(v, 'barcode', None),
                    'net_weight': getattr(v, 'net_weight', None),
                    'net_weight_unit': getattr(v, 'net_weight_unit', None),
                    'brand': getattr(product, 'brand', None),
                    'hsn_code': getattr(product, 'hsn_code', None),
                    'relevance_score': getattr(v, 'relevance_score', 0)
                })
        
        # Sort results
        results = sort_search_results(results, sort_by)
        
        # Prepare response
        response_data = {
            'keyword': keyword,
            'total_results': len(results),
            'search_type': search_type,
            'results': results[:100],  # Limit total results to 100
            'filters_applied': {
                'business_type': business_type,
                'category': category,
                'location_based': user_location is not None,
                'price_range': {
                    'min': min_price,
                    'max': max_price
                } if min_price or max_price else None
            },
            'sort_by': sort_by
        }
        
        return Response(response_data, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            'error': 'Search failed',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def business_search(request):
    try:
        keyword = (request.query_params.get('keyword') or '').strip()
        if not keyword:
            return Response({'error': 'keyword parameter is required'}, status=status.HTTP_400_BAD_REQUEST)

        business_type = request.query_params.get('business_type')
        latitude = request.query_params.get('lat')
        longitude = request.query_params.get('lng')
        try:
            radius_km = float(request.query_params.get('radius', 10))
        except Exception:
            radius_km = 10.0
        try:
            limit = int(request.query_params.get('limit', 20))
        except Exception:
            limit = 20
        try:
            offset = int(request.query_params.get('offset', 0))
        except Exception:
            offset = 0

        user_location = None
        if latitude and longitude:
            try:
                user_location = (float(latitude), float(longitude))
            except (TypeError, ValueError):
                user_location = None

        menu_name_sq = MenuItems.objects.filter(
            business_id=OuterRef('business_id'),
            is_active=True,
            status=True,
            item_name__icontains=keyword
        )
        menu_cat_sq = MenuItems.objects.filter(
            business_id=OuterRef('business_id'),
            is_active=True,
            status=True,
            item_category__icontains=keyword
        )
        groc_name_sq = GroceriesProducts.objects.filter(
            business_id=OuterRef('business_id'),
            product_name__icontains=keyword
        )
        groc_cat_sq = GroceriesProducts.objects.filter(
            business_id=OuterRef('business_id'),
            category__category_name__icontains=keyword
        )

        fashion_name_sq = FashionProduct.objects.filter(
            business_id=OuterRef('business_id'),
            is_active=True,
            name__icontains=keyword
        )
        fashion_cat_sq = FashionProduct.objects.filter(
            business_id=OuterRef('business_id'),
            is_active=True,
            category__category_name__icontains=keyword
        )

        businesses = Business.objects.filter(status=True)
        if business_type:
            businesses = businesses.filter(businessType=business_type)

        businesses = businesses.annotate(
            has_menu_name=Exists(menu_name_sq),
            has_menu_category=Exists(menu_cat_sq),
            has_groc_product=Exists(groc_name_sq),
            has_groc_category=Exists(groc_cat_sq),
            has_fashion_product=Exists(fashion_name_sq),
            has_fashion_category=Exists(fashion_cat_sq),
            name_exact=Case(
                When(businessName__iexact=keyword, then=Value(1)),
                default=Value(0),
                output_field=IntegerField()
            ),
            name_like=Case(
                When(businessName__iexact=keyword, then=Value(0)),
                When(businessName__icontains=keyword, then=Value(1)),
                default=Value(0),
                output_field=IntegerField()
            ),
            desc_like=Case(
                When(description__icontains=keyword, then=Value(1)),
                default=Value(0),
                output_field=IntegerField()
            ),
        ).filter(
            Q(name_exact=1) |
            Q(name_like=1) |
            Q(desc_like=1) |
            Q(has_menu_name=True) |
            Q(has_menu_category=True) |
            Q(has_groc_product=True) |
            Q(has_groc_category=True) |
            Q(has_fashion_product=True) |
            Q(has_fashion_category=True)
        )

        results = []
        for b in businesses:
            score = (
                10 * int(getattr(b, 'name_exact', 0) or 0) +
                5 * int(getattr(b, 'name_like', 0) or 0) +
                4 * (1 if getattr(b, 'has_menu_name', False) else 0) +
                3 * (1 if getattr(b, 'has_menu_category', False) else 0) +
                3 * (1 if getattr(b, 'has_groc_product', False) else 0) +
                2 * (1 if getattr(b, 'has_groc_category', False) else 0) +
                3 * (1 if getattr(b, 'has_fashion_product', False) else 0) +
                2 * (1 if getattr(b, 'has_fashion_category', False) else 0) +
                1 * int(getattr(b, 'desc_like', 0) or 0)
            )

            distance_km = None
            if user_location and b.latitude is not None and b.longitude is not None:
                try:
                    business_location = (float(b.latitude), float(b.longitude))
                    distance_km = geodesic(user_location, business_location).kilometers
                except Exception:
                    distance_km = None

            results.append({
                'business_id': b.business_id,
                'business_name': b.businessName,
                'business_type': b.businessType,
                'category': b.businessCategory,
                'image_url': get_logo_url(b, request),
                'distance_km': round(distance_km, 2) if isinstance(distance_km, (int, float)) else None,
                'relevance_score': int(score),
                'matches': [
                    m for m, ok in [
                        ('business_name', bool(getattr(b, 'name_exact', 0) or getattr(b, 'name_like', 0))),
                        ('business_description', bool(getattr(b, 'desc_like', 0))),
                        ('menu_item_name', bool(getattr(b, 'has_menu_name', False))),
                        ('menu_item_category', bool(getattr(b, 'has_menu_category', False))),
                        ('grocery_product_name', bool(getattr(b, 'has_groc_product', False))),
                        ('grocery_category_name', bool(getattr(b, 'has_groc_category', False))),
                        ('fashion_product_name', bool(getattr(b, 'has_fashion_product', False))),
                        ('fashion_category_name', bool(getattr(b, 'has_fashion_category', False))),
                    ] if ok
                ],
            })

        if user_location:
            results = [r for r in results if r.get('distance_km') is not None and r['distance_km'] <= radius_km]
            results.sort(key=lambda x: (x['distance_km'], -x['relevance_score'], x['business_name']))
        else:
            results.sort(key=lambda x: (-x['relevance_score'], x['business_name']))

        total = len(results)
        sliced = results[offset:offset + limit]

        return Response({
            'success': True,
            'keyword': keyword,
            'total': total,
            'offset': offset,
            'limit': limit,
            'results': sliced
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({
            'error': 'Business search failed',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def search_businesses(keyword, business_type, category, user_location, radius_km, min_price, max_price, limit, business_id=None):
    """Search businesses with comprehensive keyword matching and filters"""
    # Build comprehensive search query with enhanced relevance scoring
    businesses = Business.objects.filter(
        Q(businessName__icontains=keyword) |
        Q(description__icontains=keyword) |
        Q(businessCategory__icontains=keyword) |
        Q(address__icontains=keyword) |
        Q(city__icontains=keyword) |
        Q(state__icontains=keyword) |
        Q(pincode__icontains=keyword)
    ).annotate(
        relevance_score=Case(
            When(businessName__iexact=keyword, then=10),
            When(businessName__icontains=keyword, then=8),
            When(businessCategory__iexact=keyword, then=7),
            When(businessCategory__icontains=keyword, then=6),
            When(description__iexact=keyword, then=5),
            When(description__icontains=keyword, then=4),
            When(city__iexact=keyword, then=5),
            When(city__icontains=keyword, then=4),
            When(address__iexact=keyword, then=3),
            When(address__icontains=keyword, then=2),
            When(state__iexact=keyword, then=3),
            When(state__icontains=keyword, then=2),
            When(pincode__iexact=keyword, then=3),
            When(pincode__icontains=keyword, then=2),
            default=0,
            output_field=IntegerField()
        )
    ).filter(status=True)
    
    # Apply filters
    if business_type:
        businesses = businesses.filter(businessType=business_type)
    
    # Apply business_id filter if provided
    if business_id:
        businesses = businesses.filter(business_id=business_id)
    
    if category:
        businesses = businesses.filter(businessCategory__icontains=category)
    
    # Apply location-based filtering
    if user_location:
        businesses = businesses.exclude(latitude__isnull=True, longitude__isnull=True)
        nearby_businesses = []
        for business in businesses:
            if business.latitude and business.longitude:
                business_location = (business.latitude, business.longitude)
                distance = geodesic(user_location, business_location).kilometers
                if distance <= radius_km:
                    business.distance_km = round(distance, 2)
                    nearby_businesses.append(business)
        businesses = nearby_businesses
    else:
        businesses = list(businesses)
    
    # Sort by relevance and limit
    if hasattr(businesses[0] if businesses else None, 'relevance_score'):
        businesses.sort(key=lambda x: x.relevance_score, reverse=True)
    
    return businesses[:limit]


def search_menu_items(keyword, business_type, category, user_location, radius_km, min_price, max_price, limit, business_id=None):
    """Search menu items with keyword matching and filters"""
    # Build comprehensive search query across all relevant fields
    menu_items = MenuItems.objects.select_related('business_id').filter(
        Q(item_name__icontains=keyword) |
        Q(description__icontains=keyword) |
        Q(item_category__icontains=keyword) |
        Q(item_type__icontains=keyword) |
        Q(size_label__icontains=keyword) |
        Q(sku__icontains=keyword) |
        Q(preparation_time__icontains=keyword) |
        Q(business_id__businessName__icontains=keyword) |
        Q(business_id__businessCategory__icontains=keyword) |
        Q(business_id__address__icontains=keyword) |
        Q(business_id__city__icontains=keyword)
    ).annotate(
        relevance_score=Case(
            When(item_name__iexact=keyword, then=10),
            When(item_name__icontains=keyword, then=8),
            When(item_category__iexact=keyword, then=7),
            When(item_category__icontains=keyword, then=6),
            When(item_type__iexact=keyword, then=5),
            When(item_type__icontains=keyword, then=4),
            When(description__iexact=keyword, then=3),
            When(description__icontains=keyword, then=2),
            When(sku__iexact=keyword, then=3),
            When(sku__icontains=keyword, then=2),
            When(business_id__businessName__iexact=keyword, then=2),
            When(business_id__businessName__icontains=keyword, then=1),
            default=0,
            output_field=IntegerField()
        )
    ).filter(is_active=True, status=True, business_id__status=True)
    
    # Apply business_id filter if provided
    if business_id:
        menu_items = menu_items.filter(business_id__business_id=business_id)
    
    # Apply filters
    if business_type:
        menu_items = menu_items.filter(business_id__businessType=business_type)
    
    if category:
        menu_items = menu_items.filter(item_category__icontains=category)
    
    if min_price:
        menu_items = menu_items.filter(selling_price__gte=float(min_price))
    
    if max_price:
        menu_items = menu_items.filter(selling_price__lte=float(max_price))
    
    # Apply location-based filtering
    if user_location:
        menu_items = menu_items.exclude(business_id__latitude__isnull=True, business_id__longitude__isnull=True)
        nearby_items = []
        for item in menu_items:
            if item.business_id.latitude and item.business_id.longitude:
                business_location = (item.business_id.latitude, item.business_id.longitude)
                distance = geodesic(user_location, business_location).kilometers
                if distance <= radius_km:
                    item.distance_km = round(distance, 2)
                    nearby_items.append(item)
        menu_items = nearby_items
    else:
        menu_items = list(menu_items)
    
    # Sort by relevance and limit
    if hasattr(menu_items[0] if menu_items else None, 'relevance_score'):
        menu_items.sort(key=lambda x: x.relevance_score, reverse=True)
    
    return menu_items[:limit]


def search_product_items(keyword, business_type, category, user_location, radius_km, min_price, max_price, limit, business_id=None):
    """Search product items with keyword matching and filters"""
    
    # For R01 (Grocery) businesses, use GroceriesProducts and GroceriesProductVariants
    if business_type == 'R01':
        # Search GroceriesProducts (main products)
        products = GroceriesProducts.objects.select_related('business', 'category').filter(
            Q(product_name__icontains=keyword) |
            Q(description__icontains=keyword) |
            Q(category__category_name__icontains=keyword) |
            Q(sub_category__icontains=keyword) |
            Q(brand_name__icontains=keyword) |
            Q(business__businessName__icontains=keyword) |
            Q(business__businessCategory__icontains=keyword) |
            Q(business__address__icontains=keyword) |
            Q(business__city__icontains=keyword)
        ).annotate(
            relevance_score=Case(
                When(product_name__iexact=keyword, then=10),
                When(product_name__icontains=keyword, then=8),
                When(category__category_name__iexact=keyword, then=7),
                When(category__category_name__icontains=keyword, then=6),
                When(brand_name__iexact=keyword, then=5),
                When(brand_name__icontains=keyword, then=4),
                When(description__iexact=keyword, then=3),
                When(description__icontains=keyword, then=2),
                When(business__businessName__iexact=keyword, then=2),
                When(business__businessName__icontains=keyword, then=1),
                default=0,
                output_field=IntegerField()
            )
        ).filter(is_visible=True, business__status=True)
        
        # Apply business_id filter if provided
        if business_id:
            products = products.filter(business__business_id=business_id)
        
        # Apply category filter
        if category:
            products = products.filter(category__category_name__icontains=category)
        
        # Apply price filter using variants
        if min_price or max_price:
            variant_subquery = GroceriesProductVariants.objects.filter(
                product_id=OuterRef('product_id')
            ).order_by('selling_price')
            
            if min_price:
                variant_subquery = variant_subquery.filter(selling_price__gte=float(min_price))
            if max_price:
                variant_subquery = variant_subquery.filter(selling_price__lte=float(max_price))
            
            products = products.annotate(
                has_price_variant=Exists(variant_subquery)
            ).filter(has_price_variant=True)
        
        # Apply location-based filtering
        if user_location:
            products = products.exclude(business__latitude__isnull=True, business__longitude__isnull=True)
            nearby_products = []
            for product in products:
                if product.business.latitude and product.business.longitude:
                    business_location = (product.business.latitude, product.business.longitude)
                    distance = geodesic(user_location, business_location).kilometers
                    if distance <= radius_km:
                        product.distance_km = round(distance, 2)
                        nearby_products.append(product)
            products = nearby_products
        else:
            products = list(products)
        
        # Sort by relevance and limit
        if hasattr(products[0] if products else None, 'relevance_score'):
            products.sort(key=lambda x: x.relevance_score, reverse=True)
        
        return products[:limit]
    
    # For other business types, use productItems model
    else:
        product_items = productItems.objects.select_related('business_id').filter(
            Q(item_name__icontains=keyword) |
            Q(description__icontains=keyword) |
            Q(item_category__icontains=keyword) |
            Q(material__icontains=keyword) |
            Q(color__icontains=keyword) |
            Q(size__icontains=keyword) |
            Q(weight__icontains=keyword) |
            Q(unit__icontains=keyword) |
            Q(business_id__businessName__icontains=keyword) |
            Q(business_id__businessCategory__icontains=keyword) |
            Q(business_id__address__icontains=keyword) |
            Q(business_id__city__icontains=keyword)
        ).annotate(
            relevance_score=Case(
                When(item_name__iexact=keyword, then=10),
                When(item_name__icontains=keyword, then=8),
                When(item_category__iexact=keyword, then=7),
                When(item_category__icontains=keyword, then=6),
                When(material__iexact=keyword, then=5),
                When(material__icontains=keyword, then=4),
                When(color__iexact=keyword, then=5),
                When(color__icontains=keyword, then=4),
                When(size__iexact=keyword, then=5),
                When(size__icontains=keyword, then=4),
                When(description__iexact=keyword, then=3),
                When(description__icontains=keyword, then=2),
                When(business_id__businessName__iexact=keyword, then=2),
                When(business_id__businessName__icontains=keyword, then=1),
                default=0,
                output_field=IntegerField()
            )
        ).filter(is_active=True, status=True, business_id__status=True)
        
        # Apply business_id filter if provided
        if business_id:
            product_items = product_items.filter(business_id__business_id=business_id)
        
        # Apply filters
        if business_type:
            product_items = product_items.filter(business_id__businessType=business_type)
        
        if category:
            product_items = product_items.filter(item_category__icontains=category)
        
        if min_price:
            product_items = product_items.filter(selling_price__gte=float(min_price))
        
        if max_price:
            product_items = product_items.filter(selling_price__lte=float(max_price))
        
        # Apply location-based filtering
        if user_location:
            product_items = product_items.exclude(business_id__latitude__isnull=True, business_id__longitude__isnull=True)
            nearby_items = []
            for item in product_items:
                if item.business_id.latitude and item.business_id.longitude:
                    business_location = (item.business_id.latitude, item.business_id.longitude)
                    distance = geodesic(user_location, business_location).kilometers
                    if distance <= radius_km:
                        item.distance_km = round(distance, 2)
                        nearby_items.append(item)
            product_items = nearby_items
        else:
            product_items = list(product_items)
        
        # Sort by relevance and limit
        if hasattr(product_items[0] if product_items else None, 'relevance_score'):
            product_items.sort(key=lambda x: x.relevance_score, reverse=True)
        
        return product_items[:limit]


def search_fashion_items(keyword, business_type, category, user_location, radius_km, min_price, max_price, limit, business_id=None):
    """Search fashion items with comprehensive keyword matching and filters"""
    items = FashionProductVariant.objects.select_related('product', 'business_id', 'product__category').filter(
        Q(product__name__icontains=keyword) |
        Q(product__description__icontains=keyword) |
        Q(product__category__category_name__icontains=keyword) |
        Q(size__icontains=keyword) |
        Q(color__icontains=keyword) |
        Q(material__icontains=keyword) |
        Q(gender__icontains=keyword) |
        Q(sku__icontains=keyword) |
        Q(barcode__icontains=keyword) |
        Q(net_weight__icontains=keyword) |
        Q(net_weight_unit__icontains=keyword) |
        Q(product__brand__icontains=keyword) |
        Q(product__hsn_code__icontains=keyword) |
        Q(business_id__businessName__icontains=keyword) |
        Q(business_id__businessCategory__icontains=keyword) |
        Q(business_id__address__icontains=keyword) |
        Q(business_id__city__icontains=keyword)
    ).filter(is_active=True, product__is_active=True, business_id__status=True)

    # Apply business_id filter if provided
    if business_id:
        items = items.filter(business_id__business_id=business_id)

    # Add relevance scoring
    items = items.annotate(
        relevance_score=Case(
            When(product__name__iexact=keyword, then=10),
            When(product__name__icontains=keyword, then=8),
            When(product__category__category_name__iexact=keyword, then=7),
            When(product__category__category_name__icontains=keyword, then=6),
            When(size__iexact=keyword, then=5),
            When(size__icontains=keyword, then=4),
            When(color__iexact=keyword, then=5),
            When(color__icontains=keyword, then=4),
            When(material__iexact=keyword, then=5),
            When(material__icontains=keyword, then=4),
            When(gender__iexact=keyword, then=5),
            When(gender__icontains=keyword, then=4),
            When(sku__iexact=keyword, then=3),
            When(sku__icontains=keyword, then=2),
            When(product__description__iexact=keyword, then=3),
            When(product__description__icontains=keyword, then=2),
            When(product__brand__iexact=keyword, then=3),
            When(product__brand__icontains=keyword, then=2),
            When(business_id__businessName__iexact=keyword, then=2),
            When(business_id__businessName__icontains=keyword, then=1),
            default=0,
            output_field=IntegerField()
        )
    )

    if business_type:
        items = items.filter(business_id__businessType=business_type)

    if category:
        items = items.filter(product__category__category_name__icontains=category)

    if min_price:
        items = items.filter(selling_price__gte=float(min_price))

    if max_price:
        items = items.filter(selling_price__lte=float(max_price))

    items = list(items)
    if user_location:
        items = [i for i in items if getattr(getattr(i, 'business_id', None), 'latitude', None) is not None and getattr(getattr(i, 'business_id', None), 'longitude', None) is not None]
        nearby = []
        for it in items:
            try:
                b = getattr(it, 'business_id', None)
                business_location = (float(b.latitude), float(b.longitude))
                distance = geodesic(user_location, business_location).kilometers
                if distance <= radius_km:
                    it.distance_km = round(distance, 2)
                    nearby.append(it)
            except Exception:
                continue
        items = nearby

    return items[:limit]


def sort_search_results(results, sort_by):
    """Sort search results based on specified criteria"""
    if sort_by == 'distance' and any(r.get('distance_km') for r in results):
        # Sort by distance (closest first), then by relevance
        results.sort(key=lambda x: (x.get('distance_km') or float('inf'), -x.get('relevance_score', 0)))
    elif sort_by == 'price':
        # Sort by price (lowest first)
        results.sort(key=lambda x: x.get('price') or float('inf'))
    elif sort_by == 'rating':
        # Sort by rating (highest first)
        results.sort(key=lambda x: x.get('rating') or 0, reverse=True)
    else:  # relevance (default)
        # Sort by result type priority and relevance
        type_priority = {'business': 1, 'menu_item': 2, 'product_item': 3, 'fashion_item': 3}
        results.sort(key=lambda x: (type_priority.get(x.get('result_type'), 4), -x.get('relevance_score', 0)))
    
    return results


def get_logo_url(business, request):
    """Helper function to get business logo URL"""
    if request and business.logo:
        return request.build_absolute_uri(f'/kirazee/{business.logo}')
    return None


def get_item_image_url(item, request):
    """Helper function to get item image URL"""
    if request and item.item_image:
        return request.build_absolute_uri(f'/kirazee/{item.item_image}')
    return None


def build_absolute_media_url(request, path):
    """Build absolute URL for a stored media path or return as-is if already absolute."""
    if not path:
        return None
    s = str(path)
    if s.lower().startswith('http://') or s.lower().startswith('https://'):
        return s
    return request.build_absolute_uri(f'/kirazee/{s.lstrip("/")}')


@api_view(['GET'])
def item_detail(request):
    """
    Item detail view for both MenuItems (restaurant) and GroceriesProducts (grocery).

    Query params:
    - source: 'menu' or 'grocery' (optional; auto-detected if IDs provided)
    - menu_item_id: MenuItems.item_id (for source=menu)
    - product_id: GroceriesProducts.product_id (for source=grocery)
    - variant_id: Optional GroceriesProductVariants.variant_id to refine grocery counts
    
    Returns:
    - item: basic info + absolute image URL
    - order_stats: total_orders, total_quantity_sold, last_ordered_at
    """
    try:
        business_type = (request.query_params.get('type') or request.query_params.get('business_type') or '').strip().upper()
        if business_type in ['R01', 'R02', 'R08']:
            # R02: restaurant menu item details
            if business_type == 'R02':
                menu_item_id = (
                    request.query_params.get('menu_item_id')
                    or request.query_params.get('item_id')
                    or request.query_params.get('product_id')
                    or request.query_params.get('product_item_id')
                )

                try:
                    mid = int(menu_item_id)
                except (TypeError, ValueError):
                    return Response({'success': False, 'error': 'menu_item_id must be provided as integer'}, status=status.HTTP_400_BAD_REQUEST)

                item = MenuItems.objects.select_related('business_id').filter(item_id=mid, is_active=True, status=True).first()
                if not item:
                    return Response({'success': False, 'error': 'Menu item not found'}, status=status.HTTP_404_NOT_FOUND)

                image_url = get_item_image_url(item, request)
                qs = OrderItems.objects.filter(menu_item_id=mid).exclude(order_id__status=Orders.OrderStatus.CANCELLED)
                agg = qs.aggregate(
                    total_orders=Count('order_id', distinct=True),
                    total_quantity_sold=Sum('quantity'),
                    last_ordered_at=Max('created_at')
                )

                data = {
                    'success': True,
                    'type': 'R02',
                    'source': 'menu',
                    'item': {
                        'item_id': item.item_id,
                        'name': item.item_name,
                        'description': item.description or '',
                        'category': item.item_category,
                        'type': item.item_type,
                        'selling_price': float(item.selling_price) if item.selling_price is not None else None,
                        'gst_percentage': float(item.gst) if item.gst is not None else None,
                        'image_url': image_url,
                        'business_id': item.business_id.business_id,
                        'business_name': item.business_id.businessName,
                    },
                    'order_stats': {
                        'total_orders': int(agg.get('total_orders') or 0),
                        'total_quantity_sold': int(agg.get('total_quantity_sold') or 0),
                        'last_ordered_at': agg.get('last_ordered_at').isoformat() if agg.get('last_ordered_at') else None
                    }
                }
                return Response(data, status=status.HTTP_200_OK)

            # R01: grocery product details
            if business_type == 'R01':
                product_id = request.query_params.get('product_id') or request.query_params.get('product_item_id')
                variant_id = request.query_params.get('variant_id')

                pid = None
                vid = None
                try:
                    if product_id:
                        pid = int(product_id)
                    if variant_id:
                        vid = int(variant_id)
                except (TypeError, ValueError):
                    return Response({'success': False, 'error': 'product_id/variant_id must be integers'}, status=status.HTTP_400_BAD_REQUEST)

                if not pid and not vid:
                    return Response({'success': False, 'error': 'Provide product_id (or variant_id) for grocery source'}, status=status.HTTP_400_BAD_REQUEST)

                product = None
                if pid:
                    # Avoid select_related joins; product rows can exist even if legacy FK rows are missing.
                    product = GroceriesProducts.objects.filter(product_id=pid).first()
                    if not product:
                        return Response({'success': False, 'error': 'Grocery product not found'}, status=status.HTTP_404_NOT_FOUND)
                elif vid:
                    variant = GroceriesProductVariants.objects.select_related('product').filter(variant_id=vid, is_active=True).first()
                    if not variant:
                        return Response({'success': False, 'error': 'Grocery variant not found'}, status=status.HTTP_404_NOT_FOUND)
                    product = variant.product

                variants_qs = GroceriesProductVariants.objects.filter(product=product, is_active=True)
                variant_ids = list(variants_qs.values_list('variant_id', flat=True))
                min_price = variants_qs.aggregate(mp=models.Min('selling_price')).get('mp') if variants_qs.exists() else None
                max_price = variants_qs.aggregate(M=models.Max('selling_price')).get('M') if variants_qs.exists() else None

                category_name = None
                try:
                    with connection.cursor() as cursor:
                        cursor.execute(
                            "SELECT category_name FROM universal_Categories WHERE category_id = %s LIMIT 1",
                            [int(getattr(product, 'category_id', None) or 0)]
                        )
                        r = cursor.fetchone()
                        if r and r[0] is not None:
                            category_name = r[0]
                except Exception:
                    category_name = None

                business_name = None
                try:
                    biz = Business.objects.filter(business_id=getattr(product, 'business_id', None)).first()
                    business_name = getattr(biz, 'businessName', None) if biz else None
                except Exception:
                    business_name = None

                std_qs = OrderItems.objects.filter(product_item_id__in=variant_ids)
                std_qs = std_qs.exclude(order_id__status=Orders.OrderStatus.CANCELLED)
                std_agg = std_qs.aggregate(
                    total_orders=Count('order_id', distinct=True),
                    total_quantity_sold=Sum('quantity'),
                    last_ordered_at=Max('created_at')
                )

                gro_qs = GroceriesOrderItems.objects.filter(product=product)
                gro_qs = gro_qs.exclude(order__order_status='cancelled')
                gro_agg = gro_qs.aggregate(
                    total_orders=Count('order', distinct=True),
                    total_quantity_sold=Sum('quantity'),
                    last_ordered_at=Max('order__updated_at')
                )

                def _max_dt(a, b):
                    if a and b:
                        return a if a >= b else b
                    return a or b

                total_orders = int((std_agg.get('total_orders') or 0) + (gro_agg.get('total_orders') or 0))
                total_qty = int((std_agg.get('total_quantity_sold') or 0) + (gro_agg.get('total_quantity_sold') or 0))
                last_dt = _max_dt(std_agg.get('last_ordered_at'), gro_agg.get('last_ordered_at'))

                image_url = build_absolute_media_url(request, getattr(product, 'main_image', None))

                data = {
                    'success': True,
                    'type': 'R01',
                    'source': 'grocery',
                    'item': {
                        'product_id': product.product_id,
                        'name': product.product_name,
                        'brand_name': getattr(product, 'brand_name', None),
                        'description': getattr(product, 'description', '') or '',
                        'category': category_name,
                        'sub_category': getattr(product, 'sub_category', None),
                        'is_organic': bool(getattr(product, 'is_organic', False)),
                        'rating': float(product.rating) if getattr(product, 'rating', None) is not None else None,
                        'price_min': float(min_price) if min_price is not None else None,
                        'price_max': float(max_price) if max_price is not None else None,
                        'image_url': image_url,
                        'business_id': getattr(product, 'business_id', None),
                        'business_name': business_name,
                        'variants': [
                            {
                                'variant_id': v.variant_id,
                                'sku': v.sku,
                                'size': v.size,
                                'net_weight': v.net_weight,
                                'net_weight_unit': v.net_weight_unit,
                                'selling_price': float(v.selling_price) if v.selling_price is not None else None,
                                'stock': v.stock,
                            } for v in variants_qs
                        ]
                    },
                    'order_stats': {
                        'total_orders': total_orders,
                        'total_quantity_sold': total_qty,
                        'last_ordered_at': last_dt.isoformat() if last_dt else None,
                        'breakdown': {
                            'standard_orders': {
                                'orders': int(std_agg.get('total_orders') or 0),
                                'quantity': int(std_agg.get('total_quantity_sold') or 0)
                            },
                            'grocery_orders': {
                                'orders': int(gro_agg.get('total_orders') or 0),
                                'quantity': int(gro_agg.get('total_quantity_sold') or 0)
                            }
                        }
                    }
                }
                return Response(data, status=status.HTTP_200_OK)

            # R08: fashion product details
            if business_type == 'R08':
                from business.models import FashionProduct, FashionProductVariant

                product_id = request.query_params.get('product_id')
                variant_id = request.query_params.get('variant_id')

                pid = None
                vid = None
                try:
                    if product_id:
                        pid = int(product_id)
                    if variant_id:
                        vid = int(variant_id)
                except (TypeError, ValueError):
                    return Response({'success': False, 'error': 'product_id/variant_id must be integers'}, status=status.HTTP_400_BAD_REQUEST)

                if not pid and not vid:
                    return Response({'success': False, 'error': 'Provide product_id (or variant_id) for fashion source'}, status=status.HTTP_400_BAD_REQUEST)

                product = None
                if pid:
                    product = FashionProduct.objects.filter(product_id=pid, is_active=True).first()
                    if not product:
                        return Response({'success': False, 'error': 'Fashion product not found'}, status=status.HTTP_404_NOT_FOUND)
                elif vid:
                    v = FashionProductVariant.objects.select_related('product').filter(variant_id=vid, is_active=True).first()
                    if not v:
                        return Response({'success': False, 'error': 'Fashion variant not found'}, status=status.HTTP_404_NOT_FOUND)
                    product = v.product

                variants_qs = FashionProductVariant.objects.filter(product=product, is_active=True)
                variant_ids = list(variants_qs.values_list('variant_id', flat=True))

                price_min = variants_qs.aggregate(mp=models.Min('selling_price')).get('mp') if variants_qs.exists() else None
                price_max = variants_qs.aggregate(M=models.Max('selling_price')).get('M') if variants_qs.exists() else None

                business_name = None
                try:
                    business_name = getattr(getattr(product, 'business_id', None), 'businessName', None)
                except Exception:
                    business_name = None

                std_qs = OrderItems.objects.filter(product_item_id__in=variant_ids)
                std_qs = std_qs.exclude(order_id__status=Orders.OrderStatus.CANCELLED)
                std_agg = std_qs.aggregate(
                    total_orders=Count('order_id', distinct=True),
                    total_quantity_sold=Sum('quantity'),
                    last_ordered_at=Max('created_at')
                )

                data = {
                    'success': True,
                    'type': 'R08',
                    'source': 'fashion',
                    'item': {
                        'product_id': product.product_id,
                        'name': getattr(product, 'name', None),
                        'brand': getattr(product, 'brand', None),
                        'description': getattr(product, 'description', '') or '',
                        'category_id': getattr(product, 'category_id', None),
                        'subcategory': getattr(product, 'subcategory', None),
                        'rating': float(product.rating) if getattr(product, 'rating', None) is not None else None,
                        'price_min': float(price_min) if price_min is not None else None,
                        'price_max': float(price_max) if price_max is not None else None,
                        'main_image': build_absolute_media_url(request, getattr(product, 'main_image', None)),
                        'image2': build_absolute_media_url(request, getattr(product, 'image2', None)),
                        'image3': build_absolute_media_url(request, getattr(product, 'image3', None)),
                        'image4': build_absolute_media_url(request, getattr(product, 'image4', None)),
                        'business_id': getattr(getattr(product, 'business_id', None), 'business_id', None),
                        'business_name': business_name,
                        'variants': [
                            {
                                'variant_id': v.variant_id,
                                'sku': v.sku,
                                'selling_price': float(v.selling_price) if v.selling_price is not None else None,
                                'mrp': float(v.mrp) if getattr(v, 'mrp', None) is not None else None,
                                'stock_qty': int(getattr(v, 'stock_qty', 0) or 0),
                                'stock': int(getattr(v, 'stock', 0) or 0),
                                'size': getattr(v, 'size', None),
                                'color': getattr(v, 'color', None),
                                'material': getattr(v, 'material', None),
                                'gender': getattr(v, 'gender', None),
                                'attributes': getattr(v, 'attributes', None),
                            } for v in variants_qs
                        ]
                    },
                    'order_stats': {
                        'total_orders': int(std_agg.get('total_orders') or 0),
                        'total_quantity_sold': int(std_agg.get('total_quantity_sold') or 0),
                        'last_ordered_at': std_agg.get('last_ordered_at').isoformat() if std_agg.get('last_ordered_at') else None
                    }
                }
                return Response(data, status=status.HTTP_200_OK)

        source = (request.query_params.get('source') or '').strip().lower()
        menu_item_id = request.query_params.get('menu_item_id')
        product_id = request.query_params.get('product_id') or request.query_params.get('product_item_id')
        variant_id = request.query_params.get('variant_id')

        # Auto-detect source if not provided
        if not source:
            if menu_item_id:
                source = 'menu'
            elif product_id or variant_id:
                source = 'grocery'

        if source not in ['menu', 'grocery']:
            return Response({
                'success': False,
                'error': "Provide 'source' as 'menu' or 'grocery' with appropriate IDs"
            }, status=status.HTTP_400_BAD_REQUEST)

        if source == 'menu':
            # Validate
            try:
                mid = int(menu_item_id)
            except (TypeError, ValueError):
                return Response({'success': False, 'error': 'menu_item_id must be provided as integer'}, status=status.HTTP_400_BAD_REQUEST)

            # Fetch item
            item = MenuItems.objects.select_related('business_id').filter(item_id=mid, is_active=True, status=True).first()
            if not item:
                return Response({'success': False, 'error': 'Menu item not found'}, status=status.HTTP_404_NOT_FOUND)

            # Build image URL
            image_url = get_item_image_url(item, request)

            # Order stats from standard orders
            qs = OrderItems.objects.filter(menu_item_id=mid).exclude(order_id__status=Orders.OrderStatus.CANCELLED)
            agg = qs.aggregate(
                total_orders=Count('order_id', distinct=True),
                total_quantity_sold=Sum('quantity'),
                last_ordered_at=Max('created_at')
            )

            data = {
                'success': True,
                'source': 'menu',
                'item': {
                    'item_id': item.item_id,
                    'name': item.item_name,
                    'description': item.description or '',
                    'category': item.item_category,
                    'type': item.item_type,
                    'selling_price': float(item.selling_price) if item.selling_price is not None else None,
                    'gst_percentage': float(item.gst) if item.gst is not None else None,
                    'image_url': image_url,
                    'business_id': item.business_id.business_id,
                    'business_name': item.business_id.businessName,
                },
                'order_stats': {
                    'total_orders': int(agg.get('total_orders') or 0),
                    'total_quantity_sold': int(agg.get('total_quantity_sold') or 0),
                    'last_ordered_at': agg.get('last_ordered_at').isoformat() if agg.get('last_ordered_at') else None
                }
            }
            return Response(data, status=status.HTTP_200_OK)

        # Grocery product details
        # Validate
        pid = None
        vid = None
        try:
            if product_id:
                pid = int(product_id)
            if variant_id:
                vid = int(variant_id)
        except (TypeError, ValueError):
            return Response({'success': False, 'error': 'product_id/variant_id must be integers'}, status=status.HTTP_400_BAD_REQUEST)

        if not pid and not vid:
            return Response({'success': False, 'error': 'Provide product_id (or variant_id) for grocery source'}, status=status.HTTP_400_BAD_REQUEST)

        # Resolve product and variants
        product = None
        if pid:
            product = GroceriesProducts.objects.filter(product_id=pid).first()
            if not product:
                return Response({'success': False, 'error': 'Grocery product not found'}, status=status.HTTP_404_NOT_FOUND)
        elif vid:
            variant = GroceriesProductVariants.objects.select_related('product__business', 'product__category').filter(variant_id=vid, is_active=True).first()
            if not variant:
                return Response({'success': False, 'error': 'Grocery variant not found'}, status=status.HTTP_404_NOT_FOUND)
            product = variant.product

        # active variants for counts/prices
        variants_qs = GroceriesProductVariants.objects.filter(product=product, is_active=True)
        variant_ids = list(variants_qs.values_list('variant_id', flat=True))
        min_price = variants_qs.aggregate(v=Max('selling_price'))  # temp init
        min_price = variants_qs.aggregate(mp=models.Min('selling_price')).get('mp') if variants_qs.exists() else None
        max_price = variants_qs.aggregate(M=models.Max('selling_price')).get('M') if variants_qs.exists() else None

        # Standard orders (Orders + OrderItems) where product_item_id stores variant_id
        std_qs = OrderItems.objects.filter(product_item_id__in=variant_ids)
        std_qs = std_qs.exclude(order_id__status=Orders.OrderStatus.CANCELLED)
        std_agg = std_qs.aggregate(
            total_orders=Count('order_id', distinct=True),
            total_quantity_sold=Sum('quantity'),
            last_ordered_at=Max('created_at')
        )

        # Grocery system orders (Groceries_orders + Groceries_order_items) by product_id
        gro_qs = GroceriesOrderItems.objects.filter(product=product)
        gro_qs = gro_qs.exclude(order__order_status='cancelled')
        gro_agg = gro_qs.aggregate(
            total_orders=Count('order', distinct=True),
            total_quantity_sold=Sum('quantity'),
            last_ordered_at=Max('order__updated_at')
        )

        # Combine stats
        def _max_dt(a, b):
            if a and b:
                return a if a >= b else b
            return a or b

        total_orders = int((std_agg.get('total_orders') or 0) + (gro_agg.get('total_orders') or 0))
        total_qty = int((std_agg.get('total_quantity_sold') or 0) + (gro_agg.get('total_quantity_sold') or 0))
        last_dt = _max_dt(std_agg.get('last_ordered_at'), gro_agg.get('last_ordered_at'))

        image_url = build_absolute_media_url(request, product.main_image)

        data = {
            'success': True,
            'source': 'grocery',
            'item': {
                'product_id': product.product_id,
                'name': product.product_name,
                'brand_name': product.brand_name,
                'description': product.description or '',
                'category': None,
                'sub_category': product.sub_category,
                'is_organic': bool(product.is_organic),
                'rating': float(product.rating) if product.rating is not None else None,
                'price_min': float(min_price) if min_price is not None else None,
                'price_max': float(max_price) if max_price is not None else None,
                'image_url': image_url,
                'business_id': getattr(getattr(product, 'business', None), 'business_id', None) if hasattr(product, 'business') else getattr(product, 'business_id', None),
                'business_name': getattr(getattr(product, 'business', None), 'businessName', None) if hasattr(product, 'business') else None,
                'variants': [
                    {
                        'variant_id': v.variant_id,
                        'sku': v.sku,
                        'size': v.size,
                        'net_weight': v.net_weight,
                        'net_weight_unit': v.net_weight_unit,
                        'selling_price': float(v.selling_price) if v.selling_price is not None else None,
                        'stock': v.stock,
                    } for v in variants_qs
                ]
            },
            'order_stats': {
                'total_orders': total_orders,
                'total_quantity_sold': total_qty,
                'last_ordered_at': last_dt.isoformat() if last_dt else None,
                'breakdown': {
                    'standard_orders': {
                        'orders': int(std_agg.get('total_orders') or 0),
                        'quantity': int(std_agg.get('total_quantity_sold') or 0)
                    },
                    'grocery_orders': {
                        'orders': int(gro_agg.get('total_orders') or 0),
                        'quantity': int(gro_agg.get('total_quantity_sold') or 0)
                    }
                }
            }
        }
        return Response(data, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({'success': False, 'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

#get busiensses
@api_view(['POST'])
def business(request):
    business_type = request.query_params.get('type', None)
    business_id = request.query_params.get('business_id', None)

    # If business_id is provided, filter by it (with optional type filter)
    if business_id:
        if business_type:
            query = "SELECT * FROM businesses WHERE business_id = %s AND businessType = %s AND status != 2 ORDER BY created_at DESC"
            businesses = Business.objects.raw(query, [business_id, business_type])
        else:
            query = "SELECT * FROM businesses WHERE business_id = %s AND status != 2 ORDER BY created_at DESC"
            businesses = Business.objects.raw(query, [business_id])
    elif business_type:
        query = "SELECT * FROM businesses WHERE businessType = %s AND status != 2 ORDER BY created_at DESC"
        businesses = Business.objects.raw(query, [business_type])
    else:
        query = "SELECT * FROM businesses WHERE status != 2 ORDER BY created_at DESC"
        businesses = Business.objects.raw(query)

    serializer = BusinessSerializer(businesses, many=True, context={'request': request})
    return Response(serializer.data, status=status.HTTP_200_OK)


#get menu items
@api_view(['POST'])
def MenuItemsView(request):
    if request.method == 'POST':
        business_id = request.query_params.get("business_id", None)
        
        if business_id:
            query = "SELECT * FROM menuItems WHERE business_id = %s"
            menu_items = MenuItems.objects.raw(query, [business_id])
        else:
            query = "SELECT * FROM menuItems"
            menu_items = MenuItems.objects.raw(query)

        serializer = MenuItemsSerializer(menu_items, many=True, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

#get product items
@api_view(['POST'])
def productItemsView(request):
    if request.method == 'POST':
        business_id = request.query_params.get("business_id", None)
        
        if business_id:
            query = "SELECT * FROM Groceries WHERE business_id = %s"
            product_items = productItems.objects.raw(query, [business_id])
        else:
            query = "SELECT * FROM Groceries"
            product_items = productItems.objects.raw(query)

        serializer = productItemsSerializer(product_items, many=True, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

#add to cart for restaurants
@api_view(['POST'])
def AddToCartViewRES(request):
    user_id = request.GET.get("user_id")
    business_id = request.GET.get("business_id")
    item_id = request.data.get("item_id")
    quantity = int(request.data.get("quantity", 1))

    if not user_id or not business_id:
        return JsonResponse({"error": "user_id and business_id are required in URL params"}, status=400)

    try:
        user_id = int(user_id)
        item_id = int(item_id)
    except (ValueError, TypeError) as e:
        return JsonResponse({"error": "Invalid ID format", "details": str(e)}, status=400)

    # 1. Fetch item details (use raw SQL instead of ORM)
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT item_id, item_name, description, selling_price, availability_timings
            FROM menuItems 
            WHERE item_id=%s AND business_id=%s AND is_active=1 AND status=1
            """,
            [item_id, business_id],
        )
        menu_item = cursor.fetchone()

    if not menu_item:
        return JsonResponse({"error": "Menu item not found or inactive"}, status=404)

    item_id, item_name, description, selling_price, availability_timings = menu_item

    # 2. Check availability timings
    today = now().strftime("%a").lower()[:3]   # mon, tue, wed...
    current_time = now().strftime("%H:%M")

    availability = {}
    if availability_timings:
        try:
            availability = json.loads(availability_timings)  # parse string to dict
        except json.JSONDecodeError:
            availability = {}

    available_today = availability.get(today, [])

    is_available = any(
        slot.get("open") <= current_time <= slot.get("close") for slot in available_today
    )

    if not is_available:
        return JsonResponse({"error": "Item is not available in this moment"}, status=400)

    # 3. Insert or Update cart in one block
    with connection.cursor() as cursor:
        # Check if item already in cart
        cursor.execute(
            "SELECT id, quantity FROM menuCart WHERE user_id=%s AND business_id=%s AND menu_id=%s",
            [user_id, business_id, item_id],
        )
        row = cursor.fetchone()

        if row:  # Update quantity
            cart_id, existing_qty = row
            new_qty = existing_qty + quantity
            cursor.execute(
                "UPDATE menuCart SET quantity=%s, updated_at=NOW() WHERE id=%s",
                [new_qty, cart_id],
            )
            message = "Menu Cart increased with quantity"
        else:  # Insert new
            cursor.execute("SELECT COALESCE(MAX(id), 1100) + 1 FROM menuCart")
            new_id = cursor.fetchone()[0]
            cursor.execute(
                """
                INSERT INTO menuCart (id, user_id, menu_id, quantity, business_id, added_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, NOW(), NOW())
                """,
                [new_id, user_id, item_id, quantity, business_id],
            )
            cart_id, new_qty = new_id, quantity
            message = "Menu added to cart successfully"

    # 4. Build response (item details)
    item_details = {
        "item_id": item_id,
        "item_name": item_name,
        "description": description,
        "selling_price": str(selling_price),
        "quantity": new_qty,
    }

    # 5. Fetch all cart items (optimized)
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT c.id, c.menu_id, c.quantity, m.item_name, m.description, m.selling_price
            FROM menuCart c
            JOIN menuItems m ON c.menu_id = m.item_id
            WHERE c.user_id=%s AND c.business_id=%s
            """,
            [user_id, business_id],
        )
        cart_rows = cursor.fetchall()

    menu_details = [
        {
            "cart_id": r[0],
            "item_id": r[1],
            "quantity": r[2],
            "item_name": r[3],
            "description": r[4],
            "selling_price": str(r[5]),
        }
        for r in cart_rows
    ]

    return JsonResponse({
        "message": message,
        "item_details": item_details,
        "menu_details": menu_details
    }, status=200)

#add to cart for restaurants
@api_view(['POST'])
def AddToCartViewGROCERY(request):
    user_id = request.GET.get("user_id")
    business_id = request.GET.get("business_id")
    item_id = request.data.get("item_id")
    quantity = int(request.data.get("quantity", 1))

    if not user_id or not business_id:
        return JsonResponse({"error": "user_id and business_id are required in URL params"}, status=400)

    try:
        user_id = int(user_id)
        item_id = int(item_id)
    except (ValueError, TypeError) as e:
        return JsonResponse({"error": "Invalid ID format", "details": str(e)}, status=400)

    # 1. Fetch item details (use raw SQL instead of ORM)
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT item_id, item_name, description, selling_price, availability_timings
            FROM GroceryItems 
            WHERE item_id=%s AND business_id=%s AND is_active=1 AND status=1
            """,
            [item_id, business_id],
        )
        menu_item = cursor.fetchone()

    if not menu_item:
        return JsonResponse({"error": "Menu item not found or inactive"}, status=404)

    item_id, item_name, description, selling_price, availability_timings = menu_item

    # 2. Check availability timings
    # availability_timings is a datetime.time object or None
    if availability_timings:
        current_time = now().time()
        is_available = current_time >= availability_timings
    else:
        is_available = True  # If no availability set, assume always available

    if not is_available:
        return JsonResponse({"error": "This grocery item is not available at this time"}, status=400)

    # 3. Insert or Update cart in one block
    with connection.cursor() as cursor:
        # Check if item already in cart
        cursor.execute(
            "SELECT id, quantity FROM GroceryCart WHERE user_id=%s AND business_id=%s AND item_id=%s",
            [user_id, business_id, item_id],
        )
        row = cursor.fetchone()

        if row:  # Update quantity
            cart_id, existing_qty = row
            new_qty = existing_qty + quantity
            cursor.execute(
                "UPDATE GroceryCart SET quantity=%s, updated_at=NOW() WHERE id=%s",
                [new_qty, cart_id],
            )
            message = "Menu Cart increased with quantity"
        else:  # Insert new
            cursor.execute("SELECT COALESCE(MAX(id), 1100) + 1 FROM GroceryCart")
            new_id = cursor.fetchone()[0]
            cursor.execute(
                """
                INSERT INTO GroceryCart (id, user_id, item_id, quantity, business_id, added_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, NOW(), NOW())
                """,
                [new_id, user_id, item_id, quantity, business_id],
            )
            cart_id, new_qty = new_id, quantity
            message = "Menu added to cart successfully"

    # 4. Build response (item details)
    item_details = {
        "item_id": item_id,
        "item_name": item_name,
        "description": description,
        "selling_price": str(selling_price),
        "quantity": new_qty,
    }

    # 5. Fetch all cart items (optimized)
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT c.id, c.item_id, c.quantity, m.item_name, m.description, m.selling_price
            FROM GroceryCart c
            JOIN GroceryItems m ON c.item_id = m.item_id
            WHERE c.user_id=%s AND c.business_id=%s
            """,
            [user_id, business_id],
        )
        cart_rows = cursor.fetchall()

    menu_details = [
        {
            "cart_id": r[0],
            "item_id": r[1],
            "quantity": r[2],
            "item_name": r[3],
            "description": r[4],
            "selling_price": str(r[5]),
        }
        for r in cart_rows
    ]

    return JsonResponse({
        "message": message,
        "item_details": item_details,
        "menu_details": menu_details
    }, status=200)
