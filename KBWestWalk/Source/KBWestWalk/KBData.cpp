#include "KBData.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Dom/JsonObject.h"

static FVector2D ReadVec2(const TSharedPtr<FJsonValue>& V)
{
	const TArray<TSharedPtr<FJsonValue>>& A = V->AsArray();
	return FVector2D(A[0]->AsNumber(), A[1]->AsNumber());
}

bool FKBData::Load(const FString& Path, FString& OutError)
{
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *Path))
	{
		OutError = FString::Printf(TEXT("Cannot read %s"), *Path);
		return false;
	}
	TSharedPtr<FJsonObject> Root;
	TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		OutError = TEXT("shops.json is not valid JSON");
		return false;
	}

	Root->TryGetStringField(TEXT("project"), Project);
	double D;
	if (Root->TryGetNumberField(TEXT("cut_z"), D)) CutZ = D;
	const TSharedPtr<FJsonObject>* Map;
	if (Root->TryGetObjectField(TEXT("ue_map"), Map))
	{
		if ((*Map)->TryGetNumberField(TEXT("sx"), D)) SX = D;
		if ((*Map)->TryGetNumberField(TEXT("sy"), D)) SY = D;
		const TArray<TSharedPtr<FJsonValue>>* Off;
		if ((*Map)->TryGetArrayField(TEXT("offset_cm"), Off) && Off->Num() == 3)
			OffsetCm = FVector((*Off)[0]->AsNumber(), (*Off)[1]->AsNumber(), (*Off)[2]->AsNumber());
	}

	Shops.Reset();
	const TArray<TSharedPtr<FJsonValue>>* Arr;
	if (Root->TryGetArrayField(TEXT("shops"), Arr))
	{
		for (const TSharedPtr<FJsonValue>& V : *Arr)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			FKBShop S;
			O->TryGetStringField(TEXT("id"), S.Id);
			O->TryGetStringField(TEXT("status"), S.Status);
			O->TryGetStringField(TEXT("tenant"), S.Tenant);
			O->TryGetStringField(TEXT("notes"), S.Notes);
			if (O->TryGetNumberField(TEXT("area_m2"), D)) S.AreaM2 = D;
			if (O->TryGetNumberField(TEXT("floor_z"), D)) S.FloorZ = D;
			if (O->TryGetNumberField(TEXT("height"), D)) S.Height = D;
			const TArray<TSharedPtr<FJsonValue>>* P;
			if (O->TryGetArrayField(TEXT("poly"), P))
				for (const TSharedPtr<FJsonValue>& Q : *P) S.Poly.Add(ReadVec2(Q));
			if (O->TryGetArrayField(TEXT("tris"), P))
				for (const TSharedPtr<FJsonValue>& Q : *P) S.Tris.Add((int32)Q->AsNumber());
			if (O->TryGetArrayField(TEXT("centroid"), P) && P->Num() == 2)
				S.Centroid = FVector2D((*P)[0]->AsNumber(), (*P)[1]->AsNumber());
			if (S.Poly.Num() >= 3) Shops.Add(MoveTemp(S));
		}
	}

	Viewpoints.Reset();
	if (Root->TryGetArrayField(TEXT("viewpoints"), Arr))
	{
		for (const TSharedPtr<FJsonValue>& V : *Arr)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			FKBViewpoint VP;
			O->TryGetStringField(TEXT("name"), VP.Name);
			const TArray<TSharedPtr<FJsonValue>>* L;
			if (O->TryGetArrayField(TEXT("loc"), L) && L->Num() == 3)
				VP.Loc = FVector((*L)[0]->AsNumber(), (*L)[1]->AsNumber(), (*L)[2]->AsNumber());
			if (O->TryGetNumberField(TEXT("yaw"), D)) VP.Yaw = D;
			if (O->TryGetNumberField(TEXT("pitch"), D)) VP.Pitch = D;
			if (O->TryGetNumberField(TEXT("fov"), D)) VP.Fov = D;
			O->TryGetBoolField(TEXT("interior"), VP.bInterior);
			Viewpoints.Add(VP);
		}
	}
	return true;
}
