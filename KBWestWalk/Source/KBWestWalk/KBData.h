#pragma once

#include "CoreMinimal.h"

// Shop / viewpoint data loaded at runtime from Content/Data/shops.json
// (written by pipeline/extract_shops.py). Model coords: metres, Z-up, SketchUp origin.

struct FKBShop
{
	FString Id;
	FString Status;     // available | hold | sold
	FString Tenant;
	FString Notes;
	float AreaM2 = 0.f;
	float FloorZ = 0.f; // metres
	float Height = 0.f; // metres
	TArray<FVector2D> Poly;   // model metres
	TArray<int32> Tris;       // triangle indices into Poly
	FVector2D Centroid = FVector2D::ZeroVector;
};

struct FKBViewpoint
{
	FString Name;
	FVector Loc = FVector::ZeroVector; // model metres
	float Yaw = 0.f;
	float Pitch = 0.f;
	float Fov = 75.f;
	bool bInterior = true;
};

struct FKBData
{
	TArray<FKBShop> Shops;
	TArray<FKBViewpoint> Viewpoints;
	FString Project;
	// model metres -> UE cm: UE = (x*SX, y*SY, z) * 100 + Offset
	float SX = 1.f, SY = -1.f;
	FVector OffsetCm = FVector::ZeroVector;
	float CutZ = 5.8f;

	bool Load(const FString& Path, FString& OutError);

	FVector ToUE(const FVector& M) const
	{
		return FVector(M.X * SX, M.Y * SY, M.Z) * 100.f + OffsetCm;
	}
	FVector ToUE2(const FVector2D& P, float Z) const { return ToUE(FVector(P.X, P.Y, Z)); }
	// yaw measured in model frame (deg, CCW from +X) -> UE yaw
	float YawToUE(float Yaw) const { return SY < 0 ? -Yaw : Yaw; }
};
