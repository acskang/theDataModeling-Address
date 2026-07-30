from django.contrib import admin

from .models import (
    Address,
    AddressAdditionalInfo,
    AddressJibun,
    AdministrativeRegion,
    Building,
    DetailAddress,
    LegalRegion,
    LegalRegionEnglishInfo,
    RegionMapping,
    RoadName,
    RoadNameEnglishInfo,
    RoadSegment,
)


class LegalRegionEnglishInfoInline(admin.StackedInline):
    model = LegalRegionEnglishInfo
    extra = 0


@admin.register(LegalRegion)
class LegalRegionAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'level', 'parent', 'is_active')
    list_filter = ('level', 'is_active')
    search_fields = ('code', 'name')
    inlines = [LegalRegionEnglishInfoInline]


@admin.register(AdministrativeRegion)
class AdministrativeRegionAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'level', 'parent', 'is_active')
    list_filter = ('level', 'is_active')
    search_fields = ('code', 'name')


@admin.register(RegionMapping)
class RegionMappingAdmin(admin.ModelAdmin):
    list_display = ('legal_region', 'administrative_region', 'is_active')
    list_filter = ('is_active',)
    search_fields = (
        'legal_region__code',
        'legal_region__name',
        'administrative_region__code',
        'administrative_region__name',
    )


class RoadSegmentInline(admin.TabularInline):
    model = RoadSegment
    extra = 0
    fields = (
        'segment_no', 'emd_division', 'emd_code', 'emd_name',
        'road_range_start', 'road_range_end',
    )


class RoadNameEnglishInfoInline(admin.StackedInline):
    model = RoadNameEnglishInfo
    extra = 0


@admin.register(RoadName)
class RoadNameAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'sido_name', 'sigungu_name', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('code', 'name')
    inlines = [RoadSegmentInline, RoadNameEnglishInfoInline]


@admin.register(RoadSegment)
class RoadSegmentAdmin(admin.ModelAdmin):
    list_display = ('road_name', 'segment_no', 'emd_division', 'emd_code', 'emd_name')
    list_filter = ('emd_division',)
    search_fields = ('road_name__code', 'road_name__name', 'emd_code', 'emd_name')


class AddressJibunInline(admin.TabularInline):
    model = AddressJibun
    extra = 0
    fields = ('is_representative', 'sequence_no', 'legal_region', 'is_mountain', 'jibun_main_no', 'jibun_sub_no')


class AddressAdditionalInfoInline(admin.StackedInline):
    model = AddressAdditionalInfo
    extra = 0


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = (
        'management_no', 'road_segment', 'building_main_no', 'building_sub_no',
        'has_detail_address',
    )
    list_filter = ('is_active',)
    search_fields = ('management_no',)
    inlines = [AddressJibunInline, AddressAdditionalInfoInline]


class DetailAddressInline(admin.TabularInline):
    model = DetailAddress
    extra = 0
    fields = (
        'dong_name', 'floor_name', 'ho_name', 'ho_suffix_name',
        'is_underground_detail', 'sigungu_code', 'dong_seq_no',
    )


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = (
        'building_mgmt_no', 'legal_region', 'road_segment', 'building_main_no',
        'building_sub_no', 'is_apartment_complex',
    )
    list_filter = ('is_underground', 'is_apartment_complex', 'change_reason_code')
    search_fields = ('building_mgmt_no', 'building_register_name', 'detail_building_name')
    inlines = [DetailAddressInline]


@admin.register(DetailAddress)
class DetailAddressAdmin(admin.ModelAdmin):
    list_display = (
        'sigungu_code', 'dong_name', 'floor_name', 'ho_name', 'building',
        'is_underground_detail',
    )
    list_filter = ('is_underground_detail', 'change_reason_code')
    search_fields = ('dong_name', 'ho_name', 'road_address_mgmt_no')
